/**
 * Experiment E2 · Hardened Read-Only Visual-State Gate, Sample Entry Resolver & Async Playback Controller
 * UMD module: works identically in Node.js and Browser (including offline file://).
 *
 * Builds upon Experiment E1 (exp/harbor-e1 @ 527d246b) and closes all E2 state-gate requirements:
 *   1. No-param default: ONLY when NO sample param is provided at all, explicitly enters C13 demo.
 *   2. Explicit null / "" / whitespace / missing-id / unknown ID / missing fields / wrong schemaVersion /
 *      invalid or empty zoneEraStyle / contradictory unlockedZones / C01_river_locked_s0 /
 *      F05 / C07 / F06 / F07 NEVER fall back to C13:
 *        - Immediately stops playback (`playing = false`)
 *        - Clears old canvas / frame state (`canvasHasFrame = false`, invokes `onClearCanvas`)
 *        - Displays explicit rejection/block reason
 *   3. Async out-of-order race guard: monotonic `requestSeq` discards any stale late-resolving load
 *      (e.g. slow valid C13 overtaken by fast invalid missing-id or C01_river_locked_s0, and vice versa).
 *   4. Single-fire completion event: `completionEventCount` increments AT MOST ONCE when reaching/crossing
 *      crate landing (f136) in a cycle; scrubbing 136->239->136, reverse scrub, reload, or pause/resume
 *      never double-count it; `simDispatchCount === 0`, `inventoryDelta === 0`, `constructionDelta === 0`,
 *      `economicGain === 0`; explicit `resetDemo()` resets clock & completion state without fake reverse-unload.
 *   5. Strict immutability: records `snapshotSha256Before` and `snapshotSha256After` on every call;
 *      throws immediately if any snapshot byte is mutated.
 */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) {
    module.exports = factory(true);
  } else {
    root.STARFIRE_E2_STATE_GATE = factory(false);
  }
})(typeof globalThis !== 'undefined' ? globalThis : this, function (isNodeEnv) {
  'use strict';

  const nodeCrypto = isNodeEnv ? require('crypto') : null;

  const GATE_VERSION = 'E2-1.0';
  const SIM_RELEASE_LABEL = 'V3.2';
  const SUPPORTED_SCHEMA_VERSIONS = Object.freeze(['3.0.0']);
  const SUPPORTED_SCHEMA_SET = new Set(SUPPORTED_SCHEMA_VERSIONS);
  const DEFAULT_NO_PARAM_SAMPLE_ID = 'C13_wonder_100pct_complete';

  const ART_ZONE_IDS = Object.freeze(['quarry', 'farm', 'center', 'industry', 'river', 'wonder_bronze']);
  const UNCOVERED_ZONE_IDS = Object.freeze(['academy', 'wonder_stone', 'wonder_iron']);
  const ALL_V3_ZONE_IDS = Object.freeze([...ART_ZONE_IDS, ...UNCOVERED_ZONE_IDS]);

  const VALID_LAND_HABITATS = new Set(['valley', 'coastal', 'highland', 'savanna', 'taiga', 'desert', 'land']);
  const ALLOWED_GLOBAL_ERA_STYLES = new Set([1, 2, 3]);
  const ALLOWED_ERA2_ART_STYLES = new Set([1, 2]);

  const KNOWN_HANDCRAFTED_SNAPSHOT_SHA256 = new Set([
    'd73977c024c3411a7b37e15e54b883849153364179ed8d5688055537de154fcd'
  ]);

  const FORBIDDEN_BYPASS_KEYS = new Set([
    'bypass', 'bypassGate', 'forceL3', 'forceAllow', 'allowRawMatrixStress',
    'allowEra1S1Preview', 'skipValidation', 'skipSchemaCheck', 'skipUnlockCheck',
    'debugBypass', 'overrideGate', 'allowDemoWithoutGate'
  ]);

  const DEMO_POLICY = Object.freeze({
    modeTag: '动作演示',
    handcraftedModeTag: '手填演示',
    blockedModeTag: '禁止装卸',
    clockType: 'READ_ONLY_VIEW_LAYER_DEMO_CLOCK',
    simReleaseLabel: SIM_RELEASE_LABEL,
    snapshotSchemaVersion: '3.0.0',
    simMutationForbidden: true,
    simDispatchAllowed: false,
    zeroEconomicGain: true,
    singleFireCompletionEvent: true,
    hasWharfImpliesShipping: false,
    snapshotHasShippingTaskFields: false,
    wonderPlaceholderNote: '太阳阶梯塔代演青铜通海大灯塔（实验占位；模拟定义为青铜通海大灯塔，非正式命名对齐）'
  });

  // --- Pure-JS Synchronous SHA-256 (FIPS 180-4) ---
  const SHA256_K = new Uint32Array([
    0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5,
    0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174,
    0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc, 0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da,
    0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967,
    0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13, 0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85,
    0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070,
    0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3,
    0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208, 0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2
  ]);

  function utf8ToBytes(str) {
    if (typeof TextEncoder !== 'undefined') {
      return new TextEncoder().encode(str);
    }
    const bytes = [];
    for (let i = 0; i < str.length; i++) {
      let c = str.charCodeAt(i);
      if (c < 0x80) bytes.push(c);
      else if (c < 0x800) bytes.push(0xc0 | (c >> 6), 0x80 | (c & 0x3f));
      else if (c >= 0xd800 && c <= 0xdbff && i + 1 < str.length) {
        const c2 = str.charCodeAt(++i);
        const cp = 0x10000 + (((c & 0x3ff) << 10) | (c2 & 0x3ff));
        bytes.push(0xf0 | (cp >> 18), 0x80 | ((cp >> 12) & 0x3f), 0x80 | ((cp >> 6) & 0x3f), 0x80 | (cp & 0x3f));
      } else {
        bytes.push(0xe0 | (c >> 12), 0x80 | ((c >> 6) & 0x3f), 0x80 | (c & 0x3f));
      }
    }
    return new Uint8Array(bytes);
  }

  function sha256HexPureJs(str) {
    const msg = utf8ToBytes(String(str));
    const bitLenHi = Math.floor((msg.length * 8) / 0x100000000);
    const bitLenLo = (msg.length * 8) >>> 0;
    const paddedLen = Math.ceil((msg.length + 9) / 64) * 64;
    const buf = new Uint8Array(paddedLen);
    buf.set(msg, 0);
    buf[msg.length] = 0x80;
    const view = new DataView(buf.buffer);
    view.setUint32(paddedLen - 8, bitLenHi, false);
    view.setUint32(paddedLen - 4, bitLenLo, false);

    let h0 = 0x6a09e667, h1 = 0xbb67ae85, h2 = 0x3c6ef372, h3 = 0xa54ff53a;
    let h4 = 0x510e527f, h5 = 0x9b05688c, h6 = 0x1f83d9ab, h7 = 0x5be0cd19;
    const w = new Uint32Array(64);

    for (let offset = 0; offset < paddedLen; offset += 64) {
      for (let i = 0; i < 16; i++) w[i] = view.getUint32(offset + i * 4, false);
      for (let i = 16; i < 64; i++) {
        const w15 = w[i - 15];
        const s0 = ((w15 >>> 7) | (w15 << 25)) ^ ((w15 >>> 18) | (w15 << 14)) ^ (w15 >>> 3);
        const w2 = w[i - 2];
        const s1 = ((w2 >>> 17) | (w2 << 15)) ^ ((w2 >>> 19) | (w2 << 13)) ^ (w2 >>> 10);
        w[i] = (w[i - 16] + s0 + w[i - 7] + s1) >>> 0;
      }
      let a = h0, b = h1, c = h2, d = h3, e = h4, f = h5, g = h6, h = h7;
      for (let i = 0; i < 64; i++) {
        const S1 = ((e >>> 6) | (e << 26)) ^ ((e >>> 11) | (e << 21)) ^ ((e >>> 25) | (e << 7));
        const ch = (e & f) ^ (~e & g);
        const temp1 = (h + S1 + ch + SHA256_K[i] + w[i]) >>> 0;
        const S0 = ((a >>> 2) | (a << 30)) ^ ((a >>> 13) | (a << 19)) ^ ((a >>> 22) | (a << 10));
        const maj = (a & b) ^ (a & c) ^ (b & c);
        const temp2 = (S0 + maj) >>> 0;
        h = g; g = f; f = e; e = (d + temp1) >>> 0;
        d = c; c = b; b = a; a = (temp1 + temp2) >>> 0;
      }
      h0 = (h0 + a) >>> 0; h1 = (h1 + b) >>> 0; h2 = (h2 + c) >>> 0; h3 = (h3 + d) >>> 0;
      h4 = (h4 + e) >>> 0; h5 = (h5 + f) >>> 0; h6 = (h6 + g) >>> 0; h7 = (h7 + h) >>> 0;
    }
    return [h0, h1, h2, h3, h4, h5, h6, h7].map(function (x) {
      return x.toString(16).padStart(8, '0');
    }).join('');
  }

  function sha256Hex(str) {
    if (nodeCrypto) {
      return nodeCrypto.createHash('sha256').update(String(str), 'utf8').digest('hex');
    }
    return sha256HexPureJs(str);
  }

  function stableStringify(obj) {
    if (obj === null || typeof obj !== 'object') return JSON.stringify(obj);
    if (Array.isArray(obj)) return '[' + obj.map(stableStringify).join(',') + ']';
    const keys = Object.keys(obj).sort();
    return '{' + keys.map(function (k) {
      return JSON.stringify(k) + ':' + stableStringify(obj[k]);
    }).join(',') + '}';
  }

  function computeSnapshotSha256(snapshot) {
    return sha256Hex(stableStringify(snapshot));
  }

  function isPlainObject(v) {
    return v !== null && typeof v === 'object' && !Array.isArray(v);
  }

  function hasOwn(obj, key) {
    return Object.prototype.hasOwnProperty.call(obj, key);
  }

  function deepClone(obj) {
    if (obj === null || typeof obj !== 'object') return obj;
    if (Array.isArray(obj)) return obj.map(deepClone);
    const out = {};
    const keys = Object.keys(obj);
    for (let i = 0; i < keys.length; i++) out[keys[i]] = deepClone(obj[keys[i]]);
    return out;
  }

  function deepFreeze(obj) {
    if (obj === null || typeof obj !== 'object') return obj;
    const keys = Object.keys(obj);
    for (let i = 0; i < keys.length; i++) deepFreeze(obj[keys[i]]);
    return Object.freeze(obj);
  }

  function detectBypassAttempts(meta) {
    if (!isPlainObject(meta)) return [];
    const found = [];
    const keys = Object.keys(meta);
    for (let i = 0; i < keys.length; i++) {
      if (FORBIDDEN_BYPASS_KEYS.has(keys[i])) found.push(keys[i]);
    }
    return found;
  }

  function detectHandcraftedProvenance(snapshotSha256, sampleMeta) {
    if (KNOWN_HANDCRAFTED_SNAPSHOT_SHA256.has(snapshotSha256)) return true;
    if (!isPlainObject(sampleMeta)) return false;
    if (sampleMeta.category === 'handcrafted_stress') return true;
    if (sampleMeta.reachabilityVerdict === 'art_demo_only') return true;
    if (sampleMeta.e1Role === 'handcrafted_demo_only' || sampleMeta.e2Role === 'handcrafted_demo_only') return true;
    if (sampleMeta.id === 'H04_c_art_all_s2_demo') return true;
    if (isPlainObject(sampleMeta.simMeta) && sampleMeta.simMeta.engineReleaseLabel === 'Art-Only') return true;
    return false;
  }

  function makeEmptyZonePlan(id, reason) {
    return {
      id, unlocked: false, simStage: 0, simProgress: 0, simEraStyle: 0,
      renderedStage: 0, status: 'SAFE_FALLBACK', interactionEligible: false,
      playerLabel: null, debugReason: reason, artGap: null
    };
  }

  function buildBaseResult(snapshot, shaBefore, sampleMeta, ignoredBypassKeys) {
    const isHandcrafted = detectHandcraftedProvenance(shaBefore, sampleMeta);
    const zones = {};
    for (let i = 0; i < ART_ZONE_IDS.length; i++) {
      zones[ART_ZONE_IDS[i]] = makeEmptyZonePlan(ART_ZONE_IDS[i], '快照未通过门控，拒绝加载画面与装卸演示');
    }
    return {
      gateVersion: GATE_VERSION,
      simReleaseLabel: SIM_RELEASE_LABEL,
      supportedSchemaVersions: [...SUPPORTED_SCHEMA_VERSIONS],
      snapshotSchemaVersion: isPlainObject(snapshot) && typeof snapshot.schemaVersion === 'string'
        ? snapshot.schemaVersion
        : null,
      snapshotSha256Before: shaBefore,
      snapshotSha256After: shaBefore,
      snapshotSha256: shaBefore,
      snapshotSha256VerifiedUnchanged: true,
      simDispatchCount: 0,
      sampleId: isPlainObject(sampleMeta) && typeof sampleMeta.id === 'string' ? sampleMeta.id : null,
      sampleRole: isPlainObject(sampleMeta) && typeof sampleMeta.e2Role === 'string' ? sampleMeta.e2Role : null,
      verdict: 'REJECT_MALFORMED',
      displayBadge: DEMO_POLICY.blockedModeTag,
      canRenderL2: false,
      canEnterL3: false,
      canPlayHarborDemo: false,
      shouldStopPlayback: true,
      shouldClearCanvas: true,
      isHandcrafted,
      engineVerified: false,
      demoPolicy: DEMO_POLICY,
      sceneGuard: {
        status: 'REJECT_MALFORMED',
        canRenderStyleEBronzeLand: false,
        reason: '',
        validationErrors: [],
        contradictions: []
      },
      zones,
      l3Harbor: {
        allowed: false,
        canPlayHarborDemo: false,
        mode: 'BLOCKED_REJECTED',
        camera: null,
        demoModeTag: DEMO_POLICY.blockedModeTag,
        dockCargoTaskStatus: 'FORBIDDEN',
        hasWharfImpliesShipping: false,
        playerHint: null,
        debugReason: '',
        blockedLeaks: [],
        wonderPlaceholderNote: DEMO_POLICY.wonderPlaceholderNote
      },
      warnings: [],
      conflicts: [],
      ignoredBypassKeys
    };
  }

  function finalizeResult(result, snapshot, shaBefore) {
    const shaAfter = computeSnapshotSha256(snapshot);
    if (shaAfter !== shaBefore) {
      throw new Error('CRITICAL: snapshot mutated during gate evaluation (' + shaBefore + ' !== ' + shaAfter + ')');
    }
    result.snapshotSha256Before = shaBefore;
    result.snapshotSha256After = shaAfter;
    result.snapshotSha256 = shaAfter;
    result.snapshotSha256VerifiedUnchanged = (shaAfter === shaBefore);
    result.shouldStopPlayback = !result.canPlayHarborDemo;
    result.shouldClearCanvas = !result.canPlayHarborDemo;
    return result;
  }

  /**
   * Pure read-only snapshot gate (inherits all E1 G1..G5 checks, never mutates input).
   */
  function evaluateSnapshot(snapshot, sampleMeta) {
    const ignoredBypassKeys = detectBypassAttempts(sampleMeta);
    const shaBefore = computeSnapshotSha256(snapshot);
    const result = buildBaseResult(snapshot, shaBefore, sampleMeta, ignoredBypassKeys);

    if (ignoredBypassKeys.length > 0) {
      result.warnings.push('忽略禁止的调试旁路参数: ' + ignoredBypassKeys.join(', '));
    }

    if (
      isPlainObject(sampleMeta) &&
      typeof sampleMeta.expectedSnapshotSha256 === 'string' &&
      sampleMeta.expectedSnapshotSha256 !== shaBefore
    ) {
      result.verdict = 'REJECT_SNAPSHOT_HASH_MISMATCH';
      result.sceneGuard = {
        status: 'REJECT_SNAPSHOT_HASH_MISMATCH',
        canRenderStyleEBronzeLand: false,
        reason: '快照 SHA-256 校验失败：期望 ' + sampleMeta.expectedSnapshotSha256 + '，实际 ' + shaBefore + '。',
        validationErrors: ['snapshotSha256 mismatch'],
        contradictions: []
      };
      result.l3Harbor.debugReason = result.sceneGuard.reason;
      return finalizeResult(result, snapshot, shaBefore);
    }

    // Step 0: Explicit null / undefined / non-object
    if (snapshot === null || snapshot === undefined || !isPlainObject(snapshot)) {
      result.verdict = snapshot === null || snapshot === undefined ? 'REJECT_EXPLICIT_EMPTY_INPUT' : 'REJECT_MALFORMED';
      result.sceneGuard = {
        status: result.verdict,
        canRenderStyleEBronzeLand: false,
        reason: '输入快照为空值或非有效对象（禁止静默回退 C13）；已停播并清空旧画面。',
        validationErrors: ['<snapshot root object missing or null>'],
        contradictions: []
      };
      result.l3Harbor.debugReason = result.sceneGuard.reason;
      return finalizeResult(result, snapshot, shaBefore);
    }

    // G1: Strict schemaVersion allowlist ("3.0.0")
    if (typeof snapshot.schemaVersion !== 'string' || snapshot.schemaVersion.length === 0) {
      result.verdict = 'REJECT_MALFORMED';
      result.sceneGuard = {
        status: 'REJECT_MALFORMED',
        canRenderStyleEBronzeLand: false,
        reason: '快照缺少有效 schemaVersion 字段；已停播并清空旧画面。',
        validationErrors: ['schemaVersion missing or non-string'],
        contradictions: []
      };
      result.l3Harbor.debugReason = result.sceneGuard.reason;
      return finalizeResult(result, snapshot, shaBefore);
    }
    if (!SUPPORTED_SCHEMA_SET.has(snapshot.schemaVersion)) {
      result.verdict = 'REJECT_UNSUPPORTED_SCHEMA';
      result.sceneGuard = {
        status: 'REJECT_UNSUPPORTED_SCHEMA',
        canRenderStyleEBronzeLand: false,
        reason: '拒绝不支持的协议版本 schemaVersion="' + snapshot.schemaVersion + '"（仅允许 3.0.0）；已停播并清空旧画面。',
        validationErrors: ['unsupported schemaVersion: ' + snapshot.schemaVersion],
        contradictions: []
      };
      result.l3Harbor.mode = 'BLOCKED_UNSUPPORTED_SCHEMA';
      result.l3Harbor.debugReason = result.sceneGuard.reason;
      return finalizeResult(result, snapshot, shaBefore);
    }

    // G2: Strict zoneEraStyle validation
    const zes = snapshot.zoneEraStyle;
    const zesErrors = [];
    if (!isPlainObject(zes)) {
      zesErrors.push('zoneEraStyle 缺失或不是对象');
    } else {
      const zesKeys = Object.keys(zes);
      if (zesKeys.length === 0) {
        zesErrors.push('zoneEraStyle 不能为空对象 {}');
      } else {
        for (let i = 0; i < zesKeys.length; i++) {
          const k = zesKeys[i];
          const v = zes[k];
          if (typeof v !== 'number' || !Number.isInteger(v) || !ALLOWED_GLOBAL_ERA_STYLES.has(v)) {
            zesErrors.push('zoneEraStyle.' + k + '=' + JSON.stringify(v) + ' 不在允许集合 {1,2,3}');
          }
        }
        for (let i = 0; i < ART_ZONE_IDS.length; i++) {
          const z = ART_ZONE_IDS[i];
          if (!hasOwn(zes, z)) {
            zesErrors.push('zoneEraStyle 缺少青铜六区必需键 ' + z);
          } else if (
            snapshot.era === 2 &&
            (typeof zes[z] !== 'number' || !Number.isInteger(zes[z]) || !ALLOWED_ERA2_ART_STYLES.has(zes[z]))
          ) {
            zesErrors.push('Era 2 zoneEraStyle.' + z + '=' + JSON.stringify(zes[z]) + ' 不在允许集合 {1,2}');
          }
        }
      }
    }
    if (zesErrors.length > 0) {
      result.verdict = 'REJECT_INVALID_ZONE_ERA_STYLE';
      result.sceneGuard = {
        status: 'REJECT_INVALID_ZONE_ERA_STYLE',
        canRenderStyleEBronzeLand: false,
        reason: '拒绝非法或空置 zoneEraStyle：' + zesErrors.join('；') + '；已停播并清空旧画面。',
        validationErrors: zesErrors,
        contradictions: []
      };
      result.l3Harbor.mode = 'BLOCKED_INVALID_ZONE_ERA_STYLE';
      result.l3Harbor.debugReason = result.sceneGuard.reason;
      return finalizeResult(result, snapshot, shaBefore);
    }

    // G4: Strict structural & domain validation
    const valErrors = [];
    if (typeof snapshot.era !== 'number' || !Number.isInteger(snapshot.era)) valErrors.push('era 必须为整数');
    if (typeof snapshot.habitat !== 'string' || snapshot.habitat.length === 0) valErrors.push('habitat 必须为非空字符串');
    if (typeof snapshot.isAquatic !== 'boolean') valErrors.push('isAquatic 必须为布尔值');
    if (!Array.isArray(snapshot.unlockedZones)) {
      valErrors.push('unlockedZones 必须为字符串数组');
    } else {
      for (let i = 0; i < snapshot.unlockedZones.length; i++) {
        if (typeof snapshot.unlockedZones[i] !== 'string' || snapshot.unlockedZones[i].length === 0) {
          valErrors.push('unlockedZones[' + i + '] 必须为非空字符串');
        }
      }
    }

    const zs = snapshot.zoneStages;
    if (!isPlainObject(zs)) {
      valErrors.push('zoneStages 缺失或不是对象');
    } else {
      for (let i = 0; i < ART_ZONE_IDS.length; i++) {
        const z = ART_ZONE_IDS[i];
        if (!hasOwn(zs, z)) valErrors.push('zoneStages 缺少必需键 ' + z);
        else if (typeof zs[z] !== 'number' || !Number.isInteger(zs[z]) || zs[z] < 0 || zs[z] > 2) {
          valErrors.push('zoneStages.' + z + ' 必须为 0..2 整数');
        }
      }
    }

    const zp = snapshot.zoneProgress;
    if (!isPlainObject(zp)) {
      valErrors.push('zoneProgress 缺失或不是对象');
    } else {
      for (let i = 0; i < ART_ZONE_IDS.length; i++) {
        const z = ART_ZONE_IDS[i];
        if (!hasOwn(zp, z)) valErrors.push('zoneProgress 缺少必需键 ' + z);
        else if (typeof zp[z] !== 'number' || !Number.isFinite(zp[z]) || zp[z] < 0 || zp[z] > 1) {
          valErrors.push('zoneProgress.' + z + ' 必须为 [0,1] 数值');
        }
      }
    }

    const ws = snapshot.wonderStages;
    if (!isPlainObject(ws)) {
      valErrors.push('wonderStages 缺失或不是对象');
    } else if (!hasOwn(ws, 'bronze') || typeof ws.bronze !== 'number' || !Number.isInteger(ws.bronze) || ws.bronze < 0 || ws.bronze > 4) {
      valErrors.push('wonderStages.bronze 必须为 0..4 整数');
    }

    const bt = snapshot.buildingTiers;
    if (!isPlainObject(bt)) {
      valErrors.push('buildingTiers 缺失或不是对象');
    } else {
      const btKeys = Object.keys(bt);
      for (let i = 0; i < btKeys.length; i++) {
        const v = bt[btKeys[i]];
        if (typeof v !== 'number' || !Number.isInteger(v) || v < 0) {
          valErrors.push('buildingTiers.' + btKeys[i] + ' 必须为非负整数');
        }
      }
    }

    if (valErrors.length > 0) {
      result.verdict = 'REJECT_MALFORMED';
      result.sceneGuard = {
        status: 'REJECT_MALFORMED',
        canRenderStyleEBronzeLand: false,
        reason: '快照缺失字段或域值非法：' + valErrors.join('；') + '；已停播并清空旧画面。',
        validationErrors: valErrors,
        contradictions: []
      };
      result.l3Harbor.mode = 'BLOCKED_MALFORMED';
      result.l3Harbor.debugReason = result.sceneGuard.reason;
      return finalizeResult(result, snapshot, shaBefore);
    }

    // G3: Strict visual-vs-unlockedZones consistency check
    const unlockedSet = new Set(snapshot.unlockedZones);
    const contradictions = [];
    for (let i = 0; i < ALL_V3_ZONE_IDS.length; i++) {
      const z = ALL_V3_ZONE_IDS[i];
      if (unlockedSet.has(z)) continue;
      const stVal = hasOwn(zs, z) ? zs[z] : 0;
      const prVal = hasOwn(zp, z) ? zp[z] : 0;
      if (stVal > 0) contradictions.push('区位 "' + z + '" 未解锁但 zoneStages.' + z + '=' + stVal + ' > 0');
      if (prVal > 0) contradictions.push('区位 "' + z + '" 未解锁但 zoneProgress.' + z + '=' + prVal + ' > 0');
      if (z === 'wonder_bronze' && (ws.bronze || 0) > 0) contradictions.push('wonder_bronze 未解锁但 wonderStages.bronze=' + ws.bronze);
      if (z === 'river' && (bt.harbor_wharf || 0) >= 1) contradictions.push('river 未解锁但存在 harbor_wharf');
    }
    if (contradictions.length > 0) {
      result.verdict = 'REJECT_CONTRADICTORY_SNAPSHOT';
      result.sceneGuard = {
        status: 'REJECT_CONTRADICTORY_SNAPSHOT',
        canRenderStyleEBronzeLand: false,
        reason: '拒绝画面与解锁矛盾的快照：' + contradictions.join('；') + '；已停播并清空旧画面。',
        validationErrors: [],
        contradictions
      };
      result.l3Harbor.mode = 'BLOCKED_CONTRADICTORY_SNAPSHOT';
      result.l3Harbor.debugReason = result.sceneGuard.reason;
      return finalizeResult(result, snapshot, shaBefore);
    }

    if (snapshot.isAquatic === true || !VALID_LAND_HABITATS.has(snapshot.habitat)) {
      result.verdict = 'FALLBACK_UNSUPPORTED_HABITAT';
      result.sceneGuard = {
        status: 'FALLBACK_UNSUPPORTED_HABITAT',
        canRenderStyleEBronzeLand: false,
        reason: '生态不匹配（habitat="' + snapshot.habitat + '", isAquatic=' + snapshot.isAquatic + '）；禁止装卸并清空旧画面。',
        validationErrors: [],
        contradictions: []
      };
      result.l3Harbor.mode = 'BLOCKED_UNSUPPORTED_HABITAT';
      result.l3Harbor.debugReason = result.sceneGuard.reason;
      return finalizeResult(result, snapshot, shaBefore);
    }

    if (snapshot.era !== 2) {
      const status = snapshot.era === 1 ? 'FALLBACK_ERA1_NO_STONE_STYLE_E' : 'FALLBACK_UNSUPPORTED_ERA';
      result.verdict = status;
      result.sceneGuard = {
        status,
        canRenderStyleEBronzeLand: false,
        reason: 'Era ' + snapshot.era + ' 非陆地青铜 Era 2，禁止装卸并清空旧画面。',
        validationErrors: [],
        contradictions: []
      };
      result.l3Harbor.mode = 'BLOCKED_UNSUPPORTED_ERA';
      result.l3Harbor.debugReason = result.sceneGuard.reason;
      return finalizeResult(result, snapshot, shaBefore);
    }

    // Valid Era 2 Bronze Land
    result.canRenderL2 = true;
    result.sceneGuard = {
      status: 'OK_BRONZE_LAND',
      canRenderStyleEBronzeLand: true,
      reason: '通过 schema/style/unlock/domain 校验（Era 2 陆地青铜）。',
      validationErrors: [],
      contradictions: []
    };

    const hasBld = function (id) { return (bt[id] || 0) >= 1; };
    const hasKiln = hasBld('kiln');
    const hasSmelter = hasBld('bronze_smelter') || hasBld('blast_furnace');
    const hasHarborWharf = hasBld('harbor_wharf');
    const hasWatermill = hasBld('watermill');

    // Zone evaluations
    for (let i = 0; i < ART_ZONE_IDS.length; i++) {
      const z = ART_ZONE_IDS[i];
      const unlocked = unlockedSet.has(z);
      const simStage = zs[z];
      let rStage = simStage;
      let status = 'EXACT_MATCH';
      let debugReason = '';

      if (z === 'industry') {
        if (simStage === 1 && !hasKiln && !hasSmelter) { rStage = 0; status = 'SAFE_FALLBACK'; }
        else if (simStage === 2 && !hasSmelter) { rStage = hasKiln ? 1 : 0; status = hasKiln ? 'SAFE_DOWNGRADE' : 'SAFE_FALLBACK'; }
      } else if (z === 'river') {
        if (!unlocked) {
          rStage = 0;
          status = 'LOCKED_NO_SPOILER';
          debugReason = 'river 未解锁且 S0（C01 级保护）：严禁进入装卸或剧透河港。';
        } else if (simStage === 2 && !hasHarborWharf) {
          rStage = 1;
          status = 'SAFE_FALLBACK';
          debugReason = hasWatermill
            ? '水磨使 river=S2 但无 harbor_wharf（F06 例A）：禁止装卸。'
            : 'river=S2 但无 harbor_wharf：禁止装卸。';
        }
      } else if (z === 'wonder_bronze') {
        const w04 = ws.bronze;
        if (simStage === 2 && w04 >= 4) {
          rStage = (zs.center >= 2) ? 2 : 0;
          if (zs.center < 2) { status = 'SAFE_FALLBACK'; result.conflicts.push('WONDER_CENTER_DEPENDENCY_CONFLICT'); }
        } else if (simStage >= 1 || w04 >= 1 || zp[z] > 0) {
          rStage = (zs.center >= 2) ? 1 : 0;
          status = (zs.center >= 2) ? 'UNDER_CONSTRUCTION' : 'SAFE_FALLBACK';
          debugReason = '青铜奇观施工中（阶段 ' + w04 + '/4），禁止进入满建河港装卸。';
        } else {
          rStage = 0;
        }
      }

      result.zones[z] = {
        id: z, unlocked, simStage, simProgress: zp[z], simEraStyle: zes[z],
        renderedStage: rStage, status, interactionEligible: unlocked,
        playerLabel: unlocked ? z + ':S' + rStage : null,
        debugReason: debugReason || (z + ' rendered S' + rStage)
      };
    }

    // Strict E2 Harbor Unloading Entry Gate
    const blockedLeaks = [];
    if (!unlockedSet.has('river')) {
      blockedLeaks.push('river 未解锁（unlockedZones 不含 river，零剧透保护）');
    }
    for (let i = 0; i < ART_ZONE_IDS.length; i++) {
      const z = ART_ZONE_IDS[i];
      const rec = result.zones[z];
      if (!rec.unlocked && z !== 'river') blockedLeaks.push(z + ' 未解锁');
      if (zes[z] !== 2) blockedLeaks.push('zoneEraStyle.' + z + '=' + zes[z] + ' !== 2');
      if (rec.renderedStage < 2) blockedLeaks.push(z + ' 渲染态为 S' + rec.renderedStage + '（要求 S2）');
    }
    if (!hasHarborWharf) blockedLeaks.push('缺少 buildingTiers.harbor_wharf（无货港禁止装卸）');
    if (!hasSmelter) blockedLeaks.push('缺少 buildingTiers.bronze_smelter');
    if (result.conflicts.length > 0) blockedLeaks.push('存在结构依赖冲突');

    if (blockedLeaks.length === 0) {
      const isHc = result.isHandcrafted;
      result.verdict = isHc ? 'ALLOWED_HANDCRAFTED_DEMO_ONLY' : 'ALLOWED';
      result.displayBadge = isHc ? DEMO_POLICY.handcraftedModeTag : DEMO_POLICY.modeTag;
      result.canEnterL3 = true;
      result.canPlayHarborDemo = true;
      result.engineVerified = !isHc;
      result.l3Harbor = {
        allowed: true,
        canPlayHarborDemo: true,
        mode: result.verdict,
        camera: 'Cam_E0_Work',
        demoModeTag: result.displayBadge,
        dockCargoTaskStatus: 'DEMO_ONLY_NO_SIM_TASK_FIELD',
        hasWharfImpliesShipping: false,
        playerHint: isHc
          ? '手填演示（非模拟引擎产出，仅美术对照）'
          : '动作演示（只读视图时钟，不写快照/建设/库存）',
        debugReason: isHc
          ? 'H04 手填样本通过结构门控，但显式标为「手填演示」，不宣称为模拟验证态。'
          : '六区全 S2、样式全 2、含 harbor_wharf 与 bronze_smelter；允许只读动作演示。',
        blockedLeaks: [],
        wonderPlaceholderNote: DEMO_POLICY.wonderPlaceholderNote
      };
    } else {
      result.verdict = !unlockedSet.has('river') ? 'BLOCKED_RIVER_LOCKED_S0' : 'L2_SAFE_FALLBACK';
      result.displayBadge = DEMO_POLICY.blockedModeTag;
      result.canEnterL3 = false;
      result.canPlayHarborDemo = false;
      result.engineVerified = !result.isHandcrafted;
      result.l3Harbor = {
        allowed: false,
        canPlayHarborDemo: false,
        mode: result.verdict,
        camera: 'BLOCKED_HARBOR_DEMO',
        demoModeTag: DEMO_POLICY.blockedModeTag,
        dockCargoTaskStatus: 'FORBIDDEN',
        hasWharfImpliesShipping: false,
        playerHint: !unlockedSet.has('river')
          ? '河岸未解锁（S0 零剧透）：已停播并清空旧画面，禁止装卸'
          : '当前状态禁止装卸：已停播并清空旧画面',
        debugReason: '禁止装卸（' + blockedLeaks.length + ' 项未满足）：' + blockedLeaks.join('；') + '；已停播并清空旧画面。',
        blockedLeaks,
        wonderPlaceholderNote: DEMO_POLICY.wonderPlaceholderNote
      };
    }

    return finalizeResult(result, snapshot, shaBefore);
  }

  function evaluateSample(sampleEntry) {
    if (!isPlainObject(sampleEntry) || !hasOwn(sampleEntry, 'snapshot')) {
      return evaluateSnapshot(null, null);
    }
    const meta = {
      id: sampleEntry.id,
      title: sampleEntry.title,
      category: sampleEntry.category,
      group: sampleEntry.group,
      reachabilityVerdict: sampleEntry.reachabilityVerdict,
      simMeta: sampleEntry.simMeta,
      e1Role: sampleEntry.e1Role,
      e2Role: sampleEntry.e2Role,
      expectedSnapshotSha256: typeof sampleEntry.snapshotSha256 === 'string'
        ? sampleEntry.snapshotSha256
        : undefined
    };
    return evaluateSnapshot(sampleEntry.snapshot, meta);
  }

  /**
   * Build a lookup map from e2_samples.json array (indexing both full ID and short prefix key e.g. 'C13', 'C01').
   */
  function buildSampleRegistry(samplesPayload) {
    const list = Array.isArray(samplesPayload)
      ? samplesPayload
      : (isPlainObject(samplesPayload) && Array.isArray(samplesPayload.samples) ? samplesPayload.samples : []);
    const byId = Object.create(null);
    const byShort = Object.create(null);
    for (let i = 0; i < list.length; i++) {
      const s = list[i];
      if (!isPlainObject(s) || typeof s.id !== 'string') continue;
      byId[s.id] = s;
      const shortKey = s.id.split('_')[0];
      if (shortKey && !byShort[shortKey]) byShort[shortKey] = s;
    }
    return { list, byId, byShort };
  }

  /**
   * Hardened sample parameter resolver:
   * - `hasParam === false` (URL has NO `?sample` key at all): explicitly returns default C13 demo.
   * - `hasParam === true` with null / undefined / "" / whitespace: REJECT_EXPLICIT_EMPTY_INPUT (NO fallback to C13!).
   * - Unknown / missing-id string: REJECT_UNKNOWN_SAMPLE_ID (NO fallback to C13!).
   * - Known sample ID (including C01_river_locked_s0, F05, C07, F06, F07, H04, F08, C13): evaluates strictly via gate.
   */
  function resolveSampleSelection(options) {
    const opts = isPlainObject(options) ? options : {};
    const registry = opts.registry || buildSampleRegistry([]);
    const hasParam = Boolean(opts.hasParam);
    const rawParam = opts.rawParam;
    const inlineSnapshot = opts.inlineSnapshot;
    const hasInlineSnapshot = hasOwn(opts, 'inlineSnapshot');

    // Case A: Caller passed an inline snapshot directly (e.g. CE / missing-fields / explicit null)
    if (hasInlineSnapshot) {
      const gate = evaluateSnapshot(inlineSnapshot, opts.sampleMeta || null);
      return {
        resolutionKind: 'INLINE_SNAPSHOT',
        isDefaultNoParam: false,
        requestedParam: rawParam !== undefined ? rawParam : '<inline>',
        resolvedSampleId: gate.sampleId,
        gate
      };
    }

    // Case B: Truly omitted parameter (boot with no ?sample query parameter) -> explicit default C13 demo
    if (!hasParam) {
      const c13 = registry.byId[DEFAULT_NO_PARAM_SAMPLE_ID] || registry.byShort.C13;
      if (!c13) {
        const gate = evaluateSnapshot(null, { id: DEFAULT_NO_PARAM_SAMPLE_ID });
        gate.verdict = 'REJECT_MISSING_DEFAULT_SAMPLE';
        gate.sceneGuard.reason = '默认样本 C13_wonder_100pct_complete 未加载，拒绝启动播放。';
        gate.l3Harbor.debugReason = gate.sceneGuard.reason;
        return {
          resolutionKind: 'MISSING_DEFAULT_C13',
          isDefaultNoParam: true,
          requestedParam: null,
          resolvedSampleId: null,
          gate
        };
      }
      const gate = evaluateSample(c13);
      return {
        resolutionKind: 'DEFAULT_NO_PARAM_C13',
        isDefaultNoParam: true,
        requestedParam: null,
        resolvedSampleId: c13.id,
        defaultNotice: '未指定样本参数，已明确加载默认正例 C13（受控完工 · 动作演示）。',
        gate
      };
    }

    // Case C: Parameter WAS explicitly provided, but is null / undefined / empty / whitespace
    if (rawParam === null || rawParam === undefined || (typeof rawParam === 'string' && rawParam.trim() === '')) {
      const shaNull = computeSnapshotSha256(null);
      const gate = buildBaseResult(null, shaNull, null, []);
      gate.verdict = 'REJECT_EXPLICIT_EMPTY_INPUT';
      gate.displayBadge = DEMO_POLICY.blockedModeTag;
      gate.sceneGuard = {
        status: 'REJECT_EXPLICIT_EMPTY_INPUT',
        canRenderStyleEBronzeLand: false,
        reason: '显式传入空样本参数（null / "" / 空白），严禁静默回退至 C13；已停播并清空旧画面。',
        validationErrors: ['explicit empty sample parameter'],
        contradictions: []
      };
      gate.l3Harbor.mode = 'BLOCKED_EXPLICIT_EMPTY_INPUT';
      gate.l3Harbor.debugReason = gate.sceneGuard.reason;
      return {
        resolutionKind: 'REJECT_EXPLICIT_EMPTY_INPUT',
        isDefaultNoParam: false,
        requestedParam: rawParam,
        resolvedSampleId: null,
        gate
      };
    }

    // Case D: Non-string or unknown ID (e.g. "missing-id", "unknown-xyz")
    if (typeof rawParam !== 'string') {
      const shaBad = computeSnapshotSha256(rawParam);
      const gate = buildBaseResult(null, shaBad, null, []);
      gate.verdict = 'REJECT_UNKNOWN_SAMPLE_ID';
      gate.displayBadge = DEMO_POLICY.blockedModeTag;
      gate.sceneGuard = {
        status: 'REJECT_UNKNOWN_SAMPLE_ID',
        canRenderStyleEBronzeLand: false,
        reason: '非法样本 ID 类型（' + typeof rawParam + '），严禁回退至 C13；已停播并清空旧画面。',
        validationErrors: ['non-string sample parameter'],
        contradictions: []
      };
      gate.l3Harbor.mode = 'BLOCKED_UNKNOWN_SAMPLE_ID';
      gate.l3Harbor.debugReason = gate.sceneGuard.reason;
      return {
        resolutionKind: 'REJECT_UNKNOWN_SAMPLE_ID',
        isDefaultNoParam: false,
        requestedParam: rawParam,
        resolvedSampleId: null,
        gate
      };
    }

    const trimmed = rawParam.trim();
    const matched = registry.byId[trimmed] || registry.byShort[trimmed] || null;
    if (!matched) {
      const shaMiss = computeSnapshotSha256({ missingSampleId: trimmed });
      const gate = buildBaseResult(null, shaMiss, { id: trimmed }, []);
      gate.verdict = 'REJECT_UNKNOWN_SAMPLE_ID';
      gate.displayBadge = DEMO_POLICY.blockedModeTag;
      gate.sceneGuard = {
        status: 'REJECT_UNKNOWN_SAMPLE_ID',
        canRenderStyleEBronzeLand: false,
        reason: '陌生或不存在的样本 ID "' + trimmed + '"（如 missing-id），严禁回退至 C13；已停播并清空旧画面。',
        validationErrors: ['unknown sample id: ' + trimmed],
        contradictions: []
      };
      gate.l3Harbor.mode = 'BLOCKED_UNKNOWN_SAMPLE_ID';
      gate.l3Harbor.debugReason = gate.sceneGuard.reason;
      return {
        resolutionKind: 'REJECT_UNKNOWN_SAMPLE_ID',
        isDefaultNoParam: false,
        requestedParam: trimmed,
        resolvedSampleId: null,
        gate
      };
    }

    const gate = evaluateSample(matched);
    return {
      resolutionKind: gate.canPlayHarborDemo ? 'ALLOWED_SAMPLE' : 'BLOCKED_SAMPLE',
      isDefaultNoParam: false,
      requestedParam: trimmed,
      resolvedSampleId: matched.id,
      gate
    };
  }

  /**
   * Read-only E2 Harbor Playback & Async Race Controller.
   * Guarantees:
   *  - Monotonic `requestSeq` discards out-of-order late async responses.
   *  - Any failed/blocked selection stops playback AND clears canvas synchronously (0 stale pixels).
   *  - Single-fire `completionEventCount` at crate landing frame (`landingFrame = 136`), zero economic gain.
   *  - Zero mutation to snapshots (`simDispatchCount === 0`, `inventoryDelta === 0`, `constructionDelta === 0`).
   */
  function createE2HarborPlaybackController(config) {
    const cfg = isPlainObject(config) ? config : {};
    const registry = buildSampleRegistry(cfg.samplesPayload || []);
    const totalFrames = Number.isInteger(cfg.totalFrames) && cfg.totalFrames > 0 ? cfg.totalFrames : 240;
    const landingFrame = Number.isInteger(cfg.landingFrame) ? cfg.landingFrame : 136;
    const onClearCanvas = typeof cfg.onClearCanvas === 'function' ? cfg.onClearCanvas : function () {};
    const onRenderFrame = typeof cfg.onRenderFrame === 'function' ? cfg.onRenderFrame : function () {};
    const onStateChange = typeof cfg.onStateChange === 'function' ? cfg.onStateChange : function () {};

    // Record initial SHA-256 of every registered sample to prove zero mutation over lifetime
    const initialHashesById = Object.create(null);
    for (let i = 0; i < registry.list.length; i++) {
      const s = registry.list[i];
      initialHashesById[s.id] = computeSnapshotSha256(s.snapshot);
    }

    let latestRequestSeq = 0;
    let appliedRequestSeq = 0;
    let staleDiscardedCount = 0;
    const staleDiscardedLog = [];

    let activeResolution = null;
    let playing = false;
    let currentFrame = 0;
    let canvasHasFrame = false;
    let clearedCount = 0;
    let lastClearedReason = null;

    // Single-fire unloading completion event (ZERO economic/sim mutation)
    let completionEventCount = 0;
    let cycleCompleted = false;
    let replayResetCount = 0;
    let scrubCount = 0;
    let reloadCount = 0;
    const simDispatchCount = 0;
    const inventoryDelta = 0;
    const constructionDelta = 0;
    const economicGain = 0;

    function verifyAllRegistrySnapshotsUnchanged() {
      const ids = Object.keys(initialHashesById);
      for (let i = 0; i < ids.length; i++) {
        const id = ids[i];
        const cur = computeSnapshotSha256(registry.byId[id].snapshot);
        if (cur !== initialHashesById[id]) {
          throw new Error('CRITICAL: Sample snapshot mutated for ' + id + ': ' + initialHashesById[id] + ' !== ' + cur);
        }
      }
      return true;
    }

    function applyResolution(res, seq) {
      verifyAllRegistrySnapshotsUnchanged();
      appliedRequestSeq = seq;
      activeResolution = res;

      if (!res.gate.canPlayHarborDemo) {
        playing = false;
        canvasHasFrame = false;
        clearedCount += 1;
        lastClearedReason = res.gate.l3Harbor.debugReason || res.gate.sceneGuard.reason;
        onClearCanvas(lastClearedReason, res);
        onStateChange(getSnapshotState());
        return { applied: true, seq, stale: false, state: getSnapshotState() };
      }

      // Allowed sample (C13 / F08 / H04)
      lastClearedReason = null;
      currentFrame = 0;
      cycleCompleted = false;
      completionEventCount = 0;
      playing = true;
      canvasHasFrame = true;
      onRenderFrame(currentFrame, res);
      onStateChange(getSnapshotState());
      return { applied: true, seq, stale: false, state: getSnapshotState() };
    }

    function selectSync(opts) {
      const seq = ++latestRequestSeq;
      const merged = Object.assign({ registry }, opts || {});
      const res = resolveSampleSelection(merged);
      return applyResolution(res, seq);
    }

    /**
     * Async sample load with arbitrary async loader (Promise) + monotonic requestSeq guard.
     * `loaderFn` returns a Promise resolving to selection options (e.g. { hasParam, rawParam } or { inlineSnapshot, sampleMeta }).
     */
    function loadAsync(loaderFn) {
      const seq = ++latestRequestSeq;
      return Promise.resolve()
        .then(function () { return loaderFn(); })
        .then(function (resolvedOpts) {
          if (seq !== latestRequestSeq) {
            staleDiscardedCount += 1;
            const rec = {
              seq,
              latestRequestSeq,
              requestedParam: resolvedOpts && resolvedOpts.rawParam !== undefined ? resolvedOpts.rawParam : '<inline>',
              reason: 'DISCARDED_STALE_OUT_OF_ORDER_RESPONSE'
            };
            staleDiscardedLog.push(rec);
            return { applied: false, seq, stale: true, discardedRecord: rec, state: getSnapshotState() };
          }
          const merged = Object.assign({ registry }, resolvedOpts || {});
          const res = resolveSampleSelection(merged);
          return applyResolution(res, seq);
        }, function (err) {
          if (seq !== latestRequestSeq) {
            staleDiscardedCount += 1;
            const rec = { seq, latestRequestSeq, reason: 'DISCARDED_STALE_ASYNC_ERROR', error: String(err) };
            staleDiscardedLog.push(rec);
            return { applied: false, seq, stale: true, discardedRecord: rec, state: getSnapshotState() };
          }
          const gate = evaluateSnapshot(null, null);
          gate.verdict = 'REJECT_ASYNC_LOAD_ERROR';
          gate.sceneGuard.reason = '异步加载样本失败：' + String(err) + '；已停播并清空旧画面。';
          gate.l3Harbor.debugReason = gate.sceneGuard.reason;
          return applyResolution({
            resolutionKind: 'REJECT_ASYNC_LOAD_ERROR',
            isDefaultNoParam: false,
            requestedParam: '<async-error>',
            resolvedSampleId: null,
            gate
          }, seq);
        });
    }

    function maybeTriggerSingleCompletion(frameIdx) {
      if (!activeResolution || !activeResolution.gate.canPlayHarborDemo) return false;
      if (!cycleCompleted && frameIdx >= landingFrame) {
        cycleCompleted = true;
        completionEventCount += 1;
        return true;
      }
      return false;
    }

    function seekFrame(frameIdx) {
      verifyAllRegistrySnapshotsUnchanged();
      scrubCount += 1;
      if (!activeResolution || !activeResolution.gate.canPlayHarborDemo) {
        playing = false;
        canvasHasFrame = false;
        return { ok: false, reason: 'Blocked sample cannot seek or render frame', state: getSnapshotState() };
      }
      const clamped = Math.max(0, Math.min(totalFrames - 1, Math.round(frameIdx)));
      currentFrame = clamped;
      maybeTriggerSingleCompletion(currentFrame);
      canvasHasFrame = true;
      onRenderFrame(currentFrame, activeResolution);
      onStateChange(getSnapshotState());
      return { ok: true, frame: currentFrame, state: getSnapshotState() };
    }

    function stepFrame(delta) {
      if (!activeResolution || !activeResolution.gate.canPlayHarborDemo) {
        playing = false;
        canvasHasFrame = false;
        return { ok: false, reason: 'Blocked sample cannot advance', state: getSnapshotState() };
      }
      const next = currentFrame + (Number.isInteger(delta) ? delta : 1);
      if (next >= totalFrames - 1) {
        // Explicit stop at f239: NO fake seamless reverse-unload loop!
        currentFrame = totalFrames - 1;
        maybeTriggerSingleCompletion(currentFrame);
        playing = false;
        canvasHasFrame = true;
        onRenderFrame(currentFrame, activeResolution);
        onStateChange(getSnapshotState());
        return { ok: true, frame: currentFrame, reachedEndStopped: true, state: getSnapshotState() };
      }
      return seekFrame(next);
    }

    function resetDemo() {
      verifyAllRegistrySnapshotsUnchanged();
      replayResetCount += 1;
      if (!activeResolution || !activeResolution.gate.canPlayHarborDemo) {
        playing = false;
        canvasHasFrame = false;
        return { ok: false, reason: 'Blocked sample cannot reset playback', state: getSnapshotState() };
      }
      currentFrame = 0;
      cycleCompleted = false;
      completionEventCount = 0;
      playing = false;
      canvasHasFrame = true;
      onRenderFrame(currentFrame, activeResolution);
      onStateChange(getSnapshotState());
      return { ok: true, frame: 0, state: getSnapshotState() };
    }

    function simulateReload(opts) {
      verifyAllRegistrySnapshotsUnchanged();
      reloadCount += 1;
      return selectSync(opts || (activeResolution ? {
        hasParam: !activeResolution.isDefaultNoParam,
        rawParam: activeResolution.requestedParam
      } : { hasParam: false }));
    }

    function getCratePhase(frameIdx) {
      if (frameIdx < 120) return 'held';
      if (frameIdx < 136) return 'free_flight';
      return 'ship_attached';
    }

    function getSnapshotState() {
      verifyAllRegistrySnapshotsUnchanged();
      const gate = activeResolution ? activeResolution.gate : null;
      return {
        latestRequestSeq,
        appliedRequestSeq,
        staleDiscardedCount,
        staleDiscardedLog: staleDiscardedLog.slice(),
        resolutionKind: activeResolution ? activeResolution.resolutionKind : null,
        isDefaultNoParam: activeResolution ? activeResolution.isDefaultNoParam : false,
        requestedParam: activeResolution ? activeResolution.requestedParam : null,
        resolvedSampleId: activeResolution ? activeResolution.resolvedSampleId : null,
        verdict: gate ? gate.verdict : null,
        displayBadge: gate ? gate.displayBadge : null,
        canPlayHarborDemo: gate ? gate.canPlayHarborDemo : false,
        isHandcrafted: gate ? gate.isHandcrafted : false,
        playing,
        currentFrame,
        cratePhase: getCratePhase(currentFrame),
        canvasHasFrame,
        clearedCount,
        lastClearedReason,
        completionEventCount,
        cycleCompleted,
        replayResetCount,
        scrubCount,
        reloadCount,
        simDispatchCount,
        inventoryDelta,
        constructionDelta,
        economicGain,
        snapshotSha256Before: gate ? gate.snapshotSha256Before : null,
        snapshotSha256After: gate ? gate.snapshotSha256After : null,
        snapshotSha256VerifiedUnchanged: gate ? gate.snapshotSha256VerifiedUnchanged : true,
        allRegistryHashesIntact: true
      };
    }

    return {
      selectSync,
      loadAsync,
      seekFrame,
      stepFrame,
      resetDemo,
      simulateReload,
      getState: getSnapshotState,
      getActiveResolution: function () { return activeResolution; },
      getInitialHashesById: function () { return Object.assign({}, initialHashesById); },
      verifyAllRegistrySnapshotsUnchanged
    };
  }

  return Object.freeze({
    GATE_VERSION,
    SIM_RELEASE_LABEL,
    SUPPORTED_SCHEMA_VERSIONS,
    DEFAULT_NO_PARAM_SAMPLE_ID,
    ART_ZONE_IDS,
    UNCOVERED_ZONE_IDS,
    ALL_V3_ZONE_IDS,
    DEMO_POLICY,
    stableStringify,
    sha256Hex,
    sha256HexPureJs,
    computeSnapshotSha256,
    deepClone,
    deepFreeze,
    evaluateSnapshot,
    evaluateSample,
    buildSampleRegistry,
    resolveSampleSelection,
    createE2HarborPlaybackController
  });
});
