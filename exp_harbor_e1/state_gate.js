/**
 * Experiment E0/E1 · Strict Read-Only Visual-State Gate & Demo Clock Guard
 * UMD module: works identically in Node.js and Browser (including offline file://).
 *
 * Inherits all Experiment D entry rules (exp/visual-states-d @ d350222a) and closes
 * all 5 hardening gaps required by 01-E-Harbor.md:
 *   G1: Strict schemaVersion allowlist (only "3.0.0") -> REJECT_UNSUPPORTED_SCHEMA
 *   G2: Non-empty zoneEraStyle covering all 6 bronze_land art zones, integer values in
 *       {1, 2, 3} globally and {1, 2} on Era-2 bronze_land art zones -> REJECT_INVALID_ZONE_ERA_STYLE;
 *       L3/E0 harbor demo entry additionally requires zoneEraStyle[z] === 2 on all 6 art zones.
 *   G3: Strict visual-vs-unlockedZones consistency across all 6 art zones and all V3 zones
 *       -> REJECT_CONTRADICTORY_SNAPSHOT (cannot enter L2/L3 or play cargo demo).
 *   G4: Strict domain checks on zoneStages (int 0..2), zoneProgress (finite 0..1),
 *       wonderStages.bronze (int 0..4), unlockedZones (string[]), buildingTiers (non-negative int).
 *   G5: Zero debug bypass flags; never mutates input snapshot; exposes stableStringify,
 *       synchronous SHA-256 (Node + Browser), deepFreeze, and read-only view-layer demo session
 *       that verifies snapshot hash immutability across ticks, camera cuts, and simulated reloads.
 *
 * Read-only Simulation Contract:
 *   - Sim Core Release: V3.2 (separated strictly from Snapshot Schema "3.0.0").
 *   - NEVER mutates snapshot or dispatches simulation actions (simDispatchCount === 0).
 *   - Cargo animation is explicitly marked "动作演示" driven by a read-only view-layer demo clock,
 *     because VisualSnapshot 3.0.0 contains no shipping task/queue fields (harbor_wharf >= 1 != shipping).
 *   - Bronze Sun Temple asset explicitly noted as experimental placeholder for Bronze Great Lighthouse.
 */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) {
    module.exports = factory(true);
  } else {
    root.STARFIRE_E1_STATE_GATE = factory(false);
  }
})(typeof globalThis !== 'undefined' ? globalThis : this, function (isNodeEnv) {
  'use strict';

  const nodeCrypto = isNodeEnv ? require('crypto') : null;

  const GATE_VERSION = 'E1-1.0';
  const SIM_RELEASE_LABEL = 'V3.2';
  const SUPPORTED_SCHEMA_VERSIONS = Object.freeze(['3.0.0']);
  const SUPPORTED_SCHEMA_SET = new Set(SUPPORTED_SCHEMA_VERSIONS);

  const ART_ZONE_IDS = Object.freeze(['quarry', 'farm', 'center', 'industry', 'river', 'wonder_bronze']);
  const UNCOVERED_ZONE_IDS = Object.freeze(['academy', 'wonder_stone', 'wonder_iron']);
  const ALL_V3_ZONE_IDS = Object.freeze([...ART_ZONE_IDS, ...UNCOVERED_ZONE_IDS]);

  const VALID_LAND_HABITATS = new Set(['valley', 'coastal', 'highland', 'savanna', 'taiga', 'desert', 'land']);
  const ALLOWED_GLOBAL_ERA_STYLES = new Set([1, 2, 3]);
  const ALLOWED_ERA2_ART_STYLES = new Set([1, 2]);

  // Locked SHA-256 of H04_c_art_all_s2_demo so handcrafted provenance is detected even without sampleMeta
  const KNOWN_HANDCRAFTED_SNAPSHOT_SHA256 = new Set([
    'd73977c024c3411a7b37e15e54b883849153364179ed8d5688055537de154fcd'
  ]);

  // Known bypass/debug flag names that are strictly ignored if a caller attempts to pass them
  const FORBIDDEN_BYPASS_KEYS = new Set([
    'bypass', 'bypassGate', 'forceL3', 'forceAllow', 'allowRawMatrixStress',
    'allowEra1S1Preview', 'skipValidation', 'skipSchemaCheck', 'skipUnlockCheck',
    'debugBypass', 'overrideGate', 'allowDemoWithoutGate'
  ]);

  const DEMO_POLICY = Object.freeze({
    modeTag: '动作演示',
    clockType: 'READ_ONLY_VIEW_LAYER_DEMO_CLOCK',
    simReleaseLabel: SIM_RELEASE_LABEL,
    snapshotSchemaVersion: '3.0.0',
    simMutationForbidden: true,
    simDispatchAllowed: false,
    hasWharfImpliesShipping: false,
    snapshotHasShippingTaskFields: false,
    wonderPlaceholderNote: '太阳阶梯塔代演青铜通海大灯塔（实验占位；模拟定义为青铜通海大灯塔，非正式命名对齐）'
  });

  // --- Pure-JS Synchronous SHA-256 (FIPS 180-4) for Browser / file:// Parity ---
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
      if (c < 0x80) {
        bytes.push(c);
      } else if (c < 0x800) {
        bytes.push(0xc0 | (c >> 6), 0x80 | (c & 0x3f));
      } else if (c >= 0xd800 && c <= 0xdbff && i + 1 < str.length) {
        const c2 = str.charCodeAt(++i);
        const cp = 0x10000 + (((c & 0x3ff) << 10) | (c2 & 0x3ff));
        bytes.push(
          0xf0 | (cp >> 18),
          0x80 | ((cp >> 12) & 0x3f),
          0x80 | ((cp >> 6) & 0x3f),
          0x80 | (cp & 0x3f)
        );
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
      for (let i = 0; i < 16; i++) {
        w[i] = view.getUint32(offset + i * 4, false);
      }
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

    const words = [h0, h1, h2, h3, h4, h5, h6, h7];
    let hex = '';
    for (let i = 0; i < 8; i++) {
      hex += words[i].toString(16).padStart(8, '0');
    }
    return hex;
  }

  function sha256Hex(str) {
    if (nodeCrypto) {
      return nodeCrypto.createHash('sha256').update(String(str), 'utf8').digest('hex');
    }
    return sha256HexPureJs(str);
  }

  /**
   * Canonical JSON serializer matching states_d/scripts/export_d1_samples.js byte-for-byte.
   */
  function stableStringify(obj) {
    if (obj === null || typeof obj !== 'object') {
      return JSON.stringify(obj);
    }
    if (Array.isArray(obj)) {
      return '[' + obj.map(stableStringify).join(',') + ']';
    }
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
    for (let i = 0; i < keys.length; i++) {
      out[keys[i]] = deepClone(obj[keys[i]]);
    }
    return out;
  }

  function deepFreeze(obj) {
    if (obj === null || typeof obj !== 'object') return obj;
    const keys = Object.keys(obj);
    for (let i = 0; i < keys.length; i++) {
      deepFreeze(obj[keys[i]]);
    }
    return Object.freeze(obj);
  }

  function makeFrozenCopy(snapshot) {
    return deepFreeze(deepClone(snapshot));
  }

  function detectBypassAttempts(meta) {
    if (!isPlainObject(meta)) return [];
    const found = [];
    const keys = Object.keys(meta);
    for (let i = 0; i < keys.length; i++) {
      if (FORBIDDEN_BYPASS_KEYS.has(keys[i])) {
        found.push(keys[i]);
      }
    }
    return found;
  }

  function detectHandcraftedProvenance(snapshotSha256, sampleMeta) {
    if (KNOWN_HANDCRAFTED_SNAPSHOT_SHA256.has(snapshotSha256)) return true;
    if (!isPlainObject(sampleMeta)) return false;
    if (sampleMeta.category === 'handcrafted_stress') return true;
    if (sampleMeta.reachabilityVerdict === 'art_demo_only') return true;
    if (sampleMeta.e1Role === 'handcrafted_demo_only') return true;
    if (sampleMeta.id === 'H04_c_art_all_s2_demo') return true;
    if (isPlainObject(sampleMeta.simMeta) && sampleMeta.simMeta.engineReleaseLabel === 'Art-Only') return true;
    return false;
  }

  function makeEmptyZonePlan(id, reason) {
    return {
      id,
      unlocked: false,
      simStage: 0,
      simProgress: 0,
      simEraStyle: 0,
      renderedStage: 0,
      status: 'SAFE_FALLBACK',
      interactionEligible: false,
      playerLabel: null,
      debugReason: reason,
      artGap: null
    };
  }

  function buildBaseResult(snapshot, shaBefore, sampleMeta, ignoredBypassKeys) {
    const isHandcrafted = detectHandcraftedProvenance(shaBefore, sampleMeta);
    const zones = {};
    for (let i = 0; i < ART_ZONE_IDS.length; i++) {
      zones[ART_ZONE_IDS[i]] = makeEmptyZonePlan(ART_ZONE_IDS[i], '快照未通过门控，拒绝加载任何画层');
    }
    const uncoveredZones = {};
    for (let i = 0; i < UNCOVERED_ZONE_IDS.length; i++) {
      const uid = UNCOVERED_ZONE_IDS[i];
      uncoveredZones[uid] = {
        id: uid,
        unlocked: false,
        simStage: 0,
        simProgress: 0,
        wonderStage: uid === 'wonder_stone' || uid === 'wonder_iron' ? 0 : null,
        coverage: 'UNCOVERED_V3_ONLY',
        artSlotUsed: null
      };
    }

    return {
      gateVersion: GATE_VERSION,
      simReleaseLabel: SIM_RELEASE_LABEL,
      supportedSchemaVersions: [...SUPPORTED_SCHEMA_VERSIONS],
      snapshotSchemaVersion: isPlainObject(snapshot) && typeof snapshot.schemaVersion === 'string'
        ? snapshot.schemaVersion
        : null,
      snapshotSha256: shaBefore,
      snapshotSha256VerifiedUnchanged: true,
      sampleId: isPlainObject(sampleMeta) && typeof sampleMeta.id === 'string' ? sampleMeta.id : null,
      sampleCategory: isPlainObject(sampleMeta) && typeof sampleMeta.category === 'string' ? sampleMeta.category : null,
      sampleRole: isPlainObject(sampleMeta) && typeof sampleMeta.e1Role === 'string' ? sampleMeta.e1Role : null,
      verdict: 'REJECT_MALFORMED',
      canRenderL2: false,
      canEnterL3: false,
      canPlayHarborDemo: false,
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
      uncoveredZones,
      l3Harbor: {
        allowed: false,
        canPlayHarborDemo: false,
        mode: 'BLOCKED_REJECTED',
        camera: null,
        demoModeTag: null,
        demoClockPolicy: null,
        dockCargoTaskStatus: 'FORBIDDEN',
        hasWharfImpliesShipping: false,
        playerHint: null,
        debugReason: '',
        blockedLeaks: [],
        wonderPlaceholderNote: DEMO_POLICY.wonderPlaceholderNote
      },
      hotspots: [],
      warnings: [],
      conflicts: [],
      forbiddenAccessories: [],
      missingArtBacklog: [],
      ignoredBypassKeys
    };
  }

  function finalizeResult(result, snapshot, shaBefore) {
    const shaAfter = computeSnapshotSha256(snapshot);
    if (shaAfter !== shaBefore) {
      throw new Error(`CRITICAL: snapshot mutated during gate evaluation (${shaBefore} !== ${shaAfter})`);
    }
    result.snapshotSha256VerifiedUnchanged = (shaAfter === shaBefore);
    return result;
  }

  /**
   * Main E0/E1 Pure Read-Only State Gate.
   * NEVER mutates `snapshot` and NEVER dispatches simulation actions.
   * Accepts optional read-only `sampleMeta` for provenance only (debug bypass keys strictly ignored).
   */
  function evaluateSnapshot(snapshot, sampleMeta) {
    const ignoredBypassKeys = detectBypassAttempts(sampleMeta);
    const shaBefore = computeSnapshotSha256(snapshot);
    const result = buildBaseResult(snapshot, shaBefore, sampleMeta, ignoredBypassKeys);

    if (ignoredBypassKeys.length > 0) {
      result.warnings.push(
        `忽略不允许的调试旁路参数 (${ignoredBypassKeys.join(', ')})：E0/E1 状态门控不支持任何旁路开关。`
      );
    }

    // Optional expected-hash lock check (if caller specifies expectedSnapshotSha256)
    if (
      isPlainObject(sampleMeta) &&
      typeof sampleMeta.expectedSnapshotSha256 === 'string' &&
      sampleMeta.expectedSnapshotSha256 !== shaBefore
    ) {
      result.verdict = 'REJECT_SNAPSHOT_HASH_MISMATCH';
      result.sceneGuard = {
        status: 'REJECT_SNAPSHOT_HASH_MISMATCH',
        canRenderStyleEBronzeLand: false,
        reason: `快照 SHA-256 校验失败：期望 ${sampleMeta.expectedSnapshotSha256}，实际 ${shaBefore}。`,
        validationErrors: ['snapshotSha256 mismatch'],
        contradictions: []
      };
      result.l3Harbor.debugReason = result.sceneGuard.reason;
      result.warnings.push(result.sceneGuard.reason);
      return finalizeResult(result, snapshot, shaBefore);
    }

    // --- Step 0: Root object check ---
    if (!isPlainObject(snapshot)) {
      result.verdict = 'REJECT_MALFORMED';
      result.sceneGuard = {
        status: 'REJECT_MALFORMED',
        canRenderStyleEBronzeLand: false,
        reason: '快照不是有效对象，拒绝加载任何 L2/L3 画面或动作演示。',
        validationErrors: ['<snapshot root object>'],
        contradictions: []
      };
      result.l3Harbor.debugReason = result.sceneGuard.reason;
      result.warnings.push(result.sceneGuard.reason);
      return finalizeResult(result, snapshot, shaBefore);
    }

    // --- G1: Strict schemaVersion allowlist (ONLY "3.0.0") ---
    if (typeof snapshot.schemaVersion !== 'string' || snapshot.schemaVersion.length === 0) {
      result.verdict = 'REJECT_MALFORMED';
      result.sceneGuard = {
        status: 'REJECT_MALFORMED',
        canRenderStyleEBronzeLand: false,
        reason: '快照缺少有效字符串字段 schemaVersion，拒绝加载。',
        validationErrors: ['schemaVersion missing or non-string'],
        contradictions: []
      };
      result.l3Harbor.debugReason = result.sceneGuard.reason;
      result.warnings.push(result.sceneGuard.reason);
      return finalizeResult(result, snapshot, shaBefore);
    }
    if (!SUPPORTED_SCHEMA_SET.has(snapshot.schemaVersion)) {
      result.verdict = 'REJECT_UNSUPPORTED_SCHEMA';
      result.sceneGuard = {
        status: 'REJECT_UNSUPPORTED_SCHEMA',
        canRenderStyleEBronzeLand: false,
        reason: `拒绝未知快照协议 schemaVersion="${snapshot.schemaVersion}"（仅允许 ${SUPPORTED_SCHEMA_VERSIONS.join(', ')}；注意区分模拟核心 ${SIM_RELEASE_LABEL} 与快照协议）。`,
        validationErrors: [`unsupported schemaVersion: ${snapshot.schemaVersion}`],
        contradictions: []
      };
      result.l3Harbor.mode = 'BLOCKED_UNSUPPORTED_SCHEMA';
      result.l3Harbor.debugReason = result.sceneGuard.reason;
      result.warnings.push(result.sceneGuard.reason);
      return finalizeResult(result, snapshot, shaBefore);
    }

    // --- G2: Strict zoneEraStyle validation ---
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
            zesErrors.push(`zoneEraStyle.${k}=${JSON.stringify(v)} 不在全局允许集合 {1, 2, 3}`);
          }
        }
        for (let i = 0; i < ART_ZONE_IDS.length; i++) {
          const z = ART_ZONE_IDS[i];
          if (!hasOwn(zes, z)) {
            zesErrors.push(`zoneEraStyle 缺少青铜六区必需键 ${z}`);
          } else if (
            snapshot.era === 2 &&
            (typeof zes[z] !== 'number' || !Number.isInteger(zes[z]) || !ALLOWED_ERA2_ART_STYLES.has(zes[z]))
          ) {
            zesErrors.push(`Era 2 bronze_land 区位 zoneEraStyle.${z}=${JSON.stringify(zes[z])} 不在允许集合 {1, 2}`);
          }
        }
      }
    }
    if (zesErrors.length > 0) {
      result.verdict = 'REJECT_INVALID_ZONE_ERA_STYLE';
      result.sceneGuard = {
        status: 'REJECT_INVALID_ZONE_ERA_STYLE',
        canRenderStyleEBronzeLand: false,
        reason: `拒绝缺失、空置或不受支持的 zoneEraStyle：${zesErrors.join('；')}。`,
        validationErrors: zesErrors,
        contradictions: []
      };
      result.l3Harbor.mode = 'BLOCKED_INVALID_ZONE_ERA_STYLE';
      result.l3Harbor.debugReason = result.sceneGuard.reason;
      result.warnings.push(result.sceneGuard.reason);
      return finalizeResult(result, snapshot, shaBefore);
    }

    // --- G4: Strict structural & domain validation across required fields and all 6 art zones ---
    const valErrors = [];
    if (typeof snapshot.era !== 'number' || !Number.isInteger(snapshot.era)) {
      valErrors.push(`era=${JSON.stringify(snapshot.era)} 必须为有限整数`);
    }
    if (typeof snapshot.habitat !== 'string' || snapshot.habitat.length === 0) {
      valErrors.push('habitat 必须为非空字符串');
    }
    if (typeof snapshot.isAquatic !== 'boolean') {
      valErrors.push('isAquatic 必须为布尔值');
    }
    if (!Array.isArray(snapshot.unlockedZones)) {
      valErrors.push('unlockedZones 必须为字符串数组');
    } else {
      for (let i = 0; i < snapshot.unlockedZones.length; i++) {
        if (typeof snapshot.unlockedZones[i] !== 'string' || snapshot.unlockedZones[i].length === 0) {
          valErrors.push(`unlockedZones[${i}] 必须为非空字符串`);
        }
      }
    }

    const zs = snapshot.zoneStages;
    if (!isPlainObject(zs)) {
      valErrors.push('zoneStages 必须为对象');
    } else {
      for (let i = 0; i < ART_ZONE_IDS.length; i++) {
        const z = ART_ZONE_IDS[i];
        if (!hasOwn(zs, z)) {
          valErrors.push(`zoneStages 缺少必需键 ${z}`);
        } else if (typeof zs[z] !== 'number' || !Number.isInteger(zs[z]) || zs[z] < 0 || zs[z] > 2) {
          valErrors.push(`zoneStages.${z}=${JSON.stringify(zs[z])} 必须为 0..2 整数`);
        }
      }
      for (let i = 0; i < UNCOVERED_ZONE_IDS.length; i++) {
        const u = UNCOVERED_ZONE_IDS[i];
        if (hasOwn(zs, u) && (typeof zs[u] !== 'number' || !Number.isInteger(zs[u]) || zs[u] < 0 || zs[u] > 2)) {
          valErrors.push(`zoneStages.${u}=${JSON.stringify(zs[u])} 必须为 0..2 整数`);
        }
      }
    }

    const zp = snapshot.zoneProgress;
    if (!isPlainObject(zp)) {
      valErrors.push('zoneProgress 必须为对象');
    } else {
      for (let i = 0; i < ART_ZONE_IDS.length; i++) {
        const z = ART_ZONE_IDS[i];
        if (!hasOwn(zp, z)) {
          valErrors.push(`zoneProgress 缺少必需键 ${z}`);
        } else if (typeof zp[z] !== 'number' || !Number.isFinite(zp[z]) || zp[z] < 0 || zp[z] > 1) {
          valErrors.push(`zoneProgress.${z}=${JSON.stringify(zp[z])} 必须为 [0, 1] 有限数值`);
        }
      }
      for (let i = 0; i < UNCOVERED_ZONE_IDS.length; i++) {
        const u = UNCOVERED_ZONE_IDS[i];
        if (hasOwn(zp, u) && (typeof zp[u] !== 'number' || !Number.isFinite(zp[u]) || zp[u] < 0 || zp[u] > 1)) {
          valErrors.push(`zoneProgress.${u}=${JSON.stringify(zp[u])} 必须为 [0, 1] 有限数值`);
        }
      }
    }

    const ws = snapshot.wonderStages;
    if (!isPlainObject(ws)) {
      valErrors.push('wonderStages 必须为对象');
    } else {
      if (!hasOwn(ws, 'bronze') || typeof ws.bronze !== 'number' || !Number.isInteger(ws.bronze) || ws.bronze < 0 || ws.bronze > 4) {
        valErrors.push(`wonderStages.bronze=${JSON.stringify(ws.bronze)} 必须为 0..4 整数`);
      }
      for (const wk of ['stone', 'iron']) {
        if (hasOwn(ws, wk) && (typeof ws[wk] !== 'number' || !Number.isInteger(ws[wk]) || ws[wk] < 0 || ws[wk] > 4)) {
          valErrors.push(`wonderStages.${wk}=${JSON.stringify(ws[wk])} 必须为 0..4 整数`);
        }
      }
    }

    const bt = snapshot.buildingTiers;
    if (!isPlainObject(bt)) {
      valErrors.push('buildingTiers 必须为对象');
    } else {
      const btKeys = Object.keys(bt);
      for (let i = 0; i < btKeys.length; i++) {
        const k = btKeys[i];
        const v = bt[k];
        if (typeof v !== 'number' || !Number.isInteger(v) || v < 0) {
          valErrors.push(`buildingTiers.${k}=${JSON.stringify(v)} 必须为非负整数`);
        }
      }
    }

    if (valErrors.length > 0) {
      result.verdict = 'REJECT_MALFORMED';
      result.sceneGuard = {
        status: 'REJECT_MALFORMED',
        canRenderStyleEBronzeLand: false,
        reason: `快照字段校验失败：${valErrors.join('；')}。`,
        validationErrors: valErrors,
        contradictions: []
      };
      result.l3Harbor.mode = 'BLOCKED_MALFORMED';
      result.l3Harbor.debugReason = result.sceneGuard.reason;
      result.warnings.push(result.sceneGuard.reason);
      return finalizeResult(result, snapshot, shaBefore);
    }

    // --- G3: Strict visual-vs-unlockedZones consistency check across ALL V3 zones ---
    const unlockedSet = new Set(snapshot.unlockedZones);
    const contradictions = [];

    for (let i = 0; i < ALL_V3_ZONE_IDS.length; i++) {
      const z = ALL_V3_ZONE_IDS[i];
      if (unlockedSet.has(z)) continue;
      const stVal = hasOwn(zs, z) ? zs[z] : 0;
      const prVal = hasOwn(zp, z) ? zp[z] : 0;
      if (stVal > 0) {
        contradictions.push(`区位 "${z}" 不在 unlockedZones，但 zoneStages.${z}=${stVal} > 0`);
      }
      if (prVal > 0) {
        contradictions.push(`区位 "${z}" 不在 unlockedZones，但 zoneProgress.${z}=${prVal} > 0`);
      }
      if (z === 'wonder_bronze' && (ws.bronze || 0) > 0) {
        contradictions.push(`区位 "wonder_bronze" 不在 unlockedZones，但 wonderStages.bronze=${ws.bronze} > 0`);
      }
      if (z === 'wonder_stone' && (ws.stone || 0) > 0) {
        contradictions.push(`区位 "wonder_stone" 不在 unlockedZones，但 wonderStages.stone=${ws.stone} > 0`);
      }
      if (z === 'wonder_iron' && (ws.iron || 0) > 0) {
        contradictions.push(`区位 "wonder_iron" 不在 unlockedZones，但 wonderStages.iron=${ws.iron} > 0`);
      }
      if (z === 'river' && (bt.harbor_wharf || 0) >= 1) {
        contradictions.push(`区位 "river" 不在 unlockedZones，但 buildingTiers.harbor_wharf=${bt.harbor_wharf} >= 1`);
      }
    }

    if (contradictions.length > 0) {
      result.verdict = 'REJECT_CONTRADICTORY_SNAPSHOT';
      result.sceneGuard = {
        status: 'REJECT_CONTRADICTORY_SNAPSHOT',
        canRenderStyleEBronzeLand: false,
        reason: `拒绝画面与解锁矛盾的快照：${contradictions.join('；')}。禁止进入 L2/L3 或播放装船动作演示。`,
        validationErrors: [],
        contradictions
      };
      result.l3Harbor.mode = 'BLOCKED_CONTRADICTORY_SNAPSHOT';
      result.l3Harbor.debugReason = result.sceneGuard.reason;
      result.warnings.push(result.sceneGuard.reason);
      return finalizeResult(result, snapshot, shaBefore);
    }

    // Populate uncovered V3 zones independently (never occupy bronze_land's 6 slots)
    for (let i = 0; i < UNCOVERED_ZONE_IDS.length; i++) {
      const uid = UNCOVERED_ZONE_IDS[i];
      result.uncoveredZones[uid] = {
        id: uid,
        unlocked: unlockedSet.has(uid),
        simStage: hasOwn(zs, uid) ? zs[uid] : 0,
        simProgress: hasOwn(zp, uid) ? zp[uid] : 0,
        wonderStage: uid === 'wonder_stone' ? (ws.stone || 0) : (uid === 'wonder_iron' ? (ws.iron || 0) : null),
        coverage: 'UNCOVERED_V3_ONLY',
        artSlotUsed: null
      };
    }

    // --- Experiment D Guard 2: Habitat / Aquatic ---
    if (snapshot.isAquatic === true || !VALID_LAND_HABITATS.has(snapshot.habitat)) {
      result.verdict = 'FALLBACK_UNSUPPORTED_HABITAT';
      result.sceneGuard = {
        status: 'FALLBACK_UNSUPPORTED_HABITAT',
        canRenderStyleEBronzeLand: false,
        reason: `生态不匹配：habitat="${snapshot.habitat}", isAquatic=${snapshot.isAquatic}；bronze_land 仅支持非水栖陆地青铜。`,
        validationErrors: [],
        contradictions: []
      };
      result.l3Harbor.mode = 'BLOCKED_UNSUPPORTED_HABITAT';
      result.l3Harbor.debugReason = result.sceneGuard.reason;
      result.warnings.push(result.sceneGuard.reason);
      return finalizeResult(result, snapshot, shaBefore);
    }

    // --- Experiment D Guard 3: Era (strict Era 2 only, NO Era 1 preview bypass) ---
    if (snapshot.era !== 2) {
      const status = snapshot.era === 1 ? 'FALLBACK_ERA1_NO_STONE_STYLE_E' : 'FALLBACK_UNSUPPORTED_ERA';
      const reason = snapshot.era === 1
        ? 'Era 1（石器时代）暂无独立 Style E 画稿；严格门控拒绝加载青铜陆地画面。'
        : `Era ${snapshot.era} 超出 bronze_land (Era 2) 覆盖范围，触发安全回退。`;
      result.verdict = status;
      result.sceneGuard = {
        status,
        canRenderStyleEBronzeLand: false,
        reason,
        validationErrors: [],
        contradictions: []
      };
      result.l3Harbor.mode = 'BLOCKED_UNSUPPORTED_ERA';
      result.l3Harbor.debugReason = reason;
      result.warnings.push(reason);
      for (let i = 0; i < ART_ZONE_IDS.length; i++) {
        const z = ART_ZONE_IDS[i];
        result.zones[z].unlocked = unlockedSet.has(z);
        result.zones[z].simStage = zs[z];
        result.zones[z].simProgress = zp[z];
        result.zones[z].simEraStyle = zes[z];
        result.zones[z].debugReason = reason;
      }
      return finalizeResult(result, snapshot, shaBefore);
    }

    // --- Valid Era 2 Bronze Land L2 Layer Resolution (Inherited verbatim from Experiment D) ---
    result.canRenderL2 = true;
    result.sceneGuard = {
      status: 'OK_BRONZE_LAND',
      canRenderStyleEBronzeLand: true,
      reason: '陆地青铜 Era 2，已通过 schema/style/unlock/domain 全部门控，允许按真实状态分层渲染 L2。',
      validationErrors: [],
      contradictions: []
    };

    const hasBld = function (id) { return (bt[id] || 0) >= 1; };
    const hasKiln = hasBld('kiln');
    const hasSmelter = hasBld('bronze_smelter') || hasBld('blast_furnace');
    const hasHarborWharf = hasBld('harbor_wharf');
    const hasWatermill = hasBld('watermill');
    const hasBarterPost = hasBld('barter_post');

    // 4a. QUARRY
    {
      const z = 'quarry';
      const unlocked = unlockedSet.has(z);
      const simStage = zs[z];
      result.zones[z] = {
        id: z, unlocked, simStage, simProgress: zp[z], simEraStyle: zes[z],
        renderedStage: simStage,
        status: 'EXACT_MATCH',
        interactionEligible: unlocked,
        playerLabel: !unlocked ? null : (simStage === 0 ? '矿崖地层（尚未开发）' : (simStage === 1 ? '露天初矿' : '矿崖采场')),
        debugReason: simStage === 0 ? '保留荒野山崖' : `按 zoneStages.quarry=${simStage} 渲染 S${simStage}`,
        artGap: null
      };
    }

    // 4b. FARM
    {
      const z = 'farm';
      const unlocked = unlockedSet.has(z);
      const simStage = zs[z];
      result.zones[z] = {
        id: z, unlocked, simStage, simProgress: zp[z], simEraStyle: zes[z],
        renderedStage: simStage,
        status: 'EXACT_MATCH',
        interactionEligible: unlocked,
        playerLabel: !unlocked ? null : (simStage === 0 ? '河谷耕区（尚未开垦）' : (simStage === 1 ? '初垦梯田' : '灌溉良田')),
        debugReason: simStage === 0 ? '保留荒野坡地' : `按 zoneStages.farm=${simStage} 渲染 S${simStage}`,
        artGap: null
      };
    }

    // 4c. CENTER
    {
      const z = 'center';
      const unlocked = unlockedSet.has(z);
      const simStage = zs[z];
      let artGap = null;
      if (simStage === 2 && zs.wonder_bronze === 0) {
        artGap = 'CENTER_S2_CONTAINS_BAKED_ACROPOLIS_DOME';
      }
      result.zones[z] = {
        id: z, unlocked, simStage, simProgress: zp[z], simEraStyle: zes[z],
        renderedStage: simStage,
        status: 'EXACT_MATCH',
        interactionEligible: unlocked,
        playerLabel: !unlocked ? null : (simStage === 0 ? '中心聚落（尚未建设）' : (simStage === 1 ? '高台木寨' : '城邦中心')),
        debugReason: simStage === 0 ? '保留荒野台地' : `按 zoneStages.center=${simStage} 渲染 S${simStage}`,
        artGap
      };
    }

    // 4d. INDUSTRY (Strict anti-furnace-leakage check against buildingTiers)
    {
      const z = 'industry';
      const unlocked = unlockedSet.has(z);
      const simStage = zs[z];
      let rStage = simStage;
      let status = 'EXACT_MATCH';
      let debugReason = '';
      let artGap = null;

      if (simStage === 0) {
        rStage = 0;
        debugReason = 'industry 0 建筑，保留荒野左坡（零铸炉/零烟/零火光）。';
        result.forbiddenAccessories.push('industry: 禁止铸炉、炉口亮斑、烟柱与炉工');
      } else if (simStage === 1 && !hasKiln && !hasSmelter) {
        rStage = 0;
        status = 'SAFE_FALLBACK';
        artGap = 'INDUSTRY_S1_WOOD_ONLY_NO_NON_KILN_ART';
        debugReason = '仅伐木/木作设施（无 kiln/bronze_smelter），回退荒野防燃烧土窑提前泄露。';
        result.missingArtBacklog.push(artGap);
      } else if (simStage === 2 && !hasSmelter) {
        if (hasKiln) {
          rStage = 1;
          status = 'SAFE_DOWNGRADE';
          artGap = 'INDUSTRY_S2_KILN_NO_SMELTER_DOWNGRADE_S1';
          debugReason = 'industry S2 但缺 bronze_smelter，保守降级至 S1 土窑层。';
        } else {
          rStage = 0;
          status = 'SAFE_FALLBACK';
          artGap = 'INDUSTRY_S2_WOOD_ONLY_NO_FURNACE_ART';
          debugReason = 'industry S2 但无窑无炉，回退荒野左坡防铸炉提前泄露。';
        }
        result.missingArtBacklog.push(artGap);
      } else {
        debugReason = rStage === 2
          ? '含 bronze_smelter 且 industry=S2，渲染去人版青铜铸坊。'
          : '含 kiln 且 industry=S1，渲染 S1 土窑冶营。';
      }

      result.zones[z] = {
        id: z, unlocked, simStage, simProgress: zp[z], simEraStyle: zes[z],
        renderedStage: rStage,
        status,
        interactionEligible: unlocked,
        playerLabel: !unlocked ? null : (simStage === 0 ? '工坊区域（尚未建设）' : (rStage === 0 ? '伐木林营区' : (rStage === 1 ? '土窑冶营' : '青铜铸坊'))),
        debugReason,
        artGap,
        buildingSignals: { hasKiln, hasSmelter }
      };
    }

    // 4e. RIVER (Strict differentiation: locked S0 vs unlocked S0 vs S1 vs S2-watermill vs S2-wharf)
    {
      const z = 'river';
      const unlocked = unlockedSet.has(z);
      const simStage = zs[z];
      let rStage = simStage;
      let status = 'EXACT_MATCH';
      let debugReason = '';
      let artGap = null;
      let playerLabel = null;

      if (!unlocked) {
        rStage = 0;
        playerLabel = null;
        debugReason = 'river 未解锁且 S0；保持荒野河湾，零剧透。';
        result.forbiddenAccessories.push('river: 禁止斜桥、火盆、货港码头、商船与河港建筑名');
      } else if (simStage === 0) {
        rStage = 0;
        playerLabel = '河岸走廊（已解锁 · 尚未建设）';
        debugReason = 'river 已解锁但 0 建筑，保留荒野河湾。';
      } else if (simStage === 1) {
        rStage = 1;
        playerLabel = hasHarborWharf ? '早期河港（货港已建 · 规模 S1）' : '早期易物渡口';
        if (hasHarborWharf) {
          artGap = 'RIVER_S1_HAS_WHARF_NO_DEDICATED_WHARF_S1_ART';
          result.missingArtBacklog.push(artGap);
        }
        debugReason = 'river S1，渲染浅滩木栈，禁止三拱石桥与货港装船任务。';
        result.forbiddenAccessories.push('river: 禁止三拱石桥、四火盆与货港装船任务');
      } else if (simStage === 2 && !hasHarborWharf) {
        // Case A (F06 / C06): watermill pushed river to S2 without harbor_wharf
        rStage = 1;
        status = 'SAFE_FALLBACK';
        playerLabel = hasWatermill ? '河岸商栈与水磨区' : '河岸商栈区';
        artGap = 'RIVER_S2_WATERMILL_NO_WHARF_ART';
        debugReason = '例 A 命中：zoneStages.river=2 但无 harbor_wharf；L2 安全回退 S1，禁止装船演示与 L3/E0 切入。';
        result.warnings.push('F06/例A：水磨使 river=S2 但无货港，保留在 L2 安全回退，禁止装船演示。');
        result.forbiddenAccessories.push('river(例A): 严禁货港装船演示、石桥货港与货运码头');
        result.missingArtBacklog.push(artGap);
      } else {
        // Case B (F05 / C07 / C13 / F08): simStage===2 && hasHarborWharf
        rStage = 2;
        playerLabel = '河港商栈与货港（S2）';
        debugReason = 'river=S2 且含 harbor_wharf；注意有货港≠正在发货（VisualSnapshot 3.0.0 无货运任务字段）。';
      }

      result.zones[z] = {
        id: z, unlocked, simStage, simProgress: zp[z], simEraStyle: zes[z],
        renderedStage: rStage,
        status,
        interactionEligible: unlocked,
        playerLabel,
        debugReason,
        artGap,
        buildingSignals: { hasBarterPost, hasWatermill, hasHarborWharf, wharfTier: bt.harbor_wharf || 0 }
      };
    }

    // 4f. WONDER_BRONZE (Dual-field wonderStages.bronze 0..4 + zoneStages.wonder_bronze 0..2 + center S2 dependency)
    {
      const z = 'wonder_bronze';
      const unlocked = unlockedSet.has(z);
      const simStage = zs[z];
      const simProgress = zp[z];
      const wStage04 = ws.bronze;
      const centerRendered = result.zones.center.renderedStage;

      let buildPhase = 'UNBUILT';
      if (simStage === 2 && wStage04 >= 4) buildPhase = 'COMPLETED';
      else if (simStage >= 1 || wStage04 >= 1 || simProgress > 0) buildPhase = 'UNDER_CONSTRUCTION';

      let rStage = 0;
      let status = 'EXACT_MATCH';
      let debugReason = '';
      let artGap = null;
      let playerLabel = null;

      if (buildPhase === 'UNBUILT') {
        rStage = 0;
        playerLabel = unlocked ? '青铜奇观基址（尚未开工）' : null;
        debugReason = 'wonder_bronze 未投入 (zoneStage=0, wonderStage=0)，不绘制奇观层。';
        result.forbiddenAccessories.push('wonder_bronze: 严禁成品金顶、日芒与奇观光柱');
      } else if (centerRendered < 2) {
        rStage = 0;
        status = 'SAFE_FALLBACK';
        artGap = 'WONDER_MISSING_INDEPENDENT_BASE_WITHOUT_CENTER_S2';
        playerLabel = buildPhase === 'COMPLETED'
          ? '青铜奇观已建成（缺无王庭基座画层 · 安全回退）'
          : '青铜奇观施工中（缺无王庭基座画层 · 安全回退）';
        debugReason = `中心依赖冲突：center=S${result.zones.center.simStage} < S2，保留真实快照并在 L2 安全回退，绝不偷偷升 center。`;
        result.conflicts.push({
          code: 'WONDER_CENTER_DEPENDENCY_CONFLICT',
          zoneId: 'wonder_bronze',
          simCenterStage: result.zones.center.simStage,
          simWonderStage: simStage,
          simWonderStage04: wStage04
        });
        result.missingArtBacklog.push(artGap);
      } else if (buildPhase === 'UNDER_CONSTRUCTION') {
        rStage = 1;
        status = wStage04 >= 2 ? 'PARTIAL_STEP_COVERAGE' : 'EXACT_MATCH';
        artGap = wStage04 >= 2
          ? 'WONDER_INTERMEDIATE_50_75_USES_SINGLE_S1_SCAFFOLD'
          : 'WONDER_ASSET_IS_SUN_TOWER_NOT_SEA_LIGHTHOUSE';
        playerLabel = `青铜奇观施工中（${Math.round(simProgress * 100)}% · 阶段 ${wStage04}/4）`;
        debugReason = '奇观在建（S1 太阳塔脚手架占位），严禁成品金顶与 L3 满建切入。';
        result.forbiddenAccessories.push('wonder_bronze(在建): 严禁成品金顶、日芒、完工光柱');
      } else {
        rStage = 2;
        status = 'EXACT_MATCH';
        artGap = 'WONDER_ASSET_IS_SUN_TOWER_NOT_SEA_LIGHTHOUSE';
        playerLabel = '青铜奇观已落成（实验标注：太阳阶梯塔代演大灯塔）';
        debugReason = 'wonder_bronze 完工 (zoneStage=2, wonderStage=4) 且 center=S2；太阳阶梯塔代演青铜通海大灯塔。';
        result.warnings.push(DEMO_POLICY.wonderPlaceholderNote);
      }

      result.zones[z] = {
        id: z, unlocked, simStage, simProgress, simEraStyle: zes[z],
        wonderStage04: wStage04,
        buildPhase,
        renderedStage: rStage,
        status,
        interactionEligible: unlocked,
        playerLabel,
        debugReason,
        artGap,
        assetSemanticMismatch: {
          simName: '青铜通海大灯塔',
          artName: '青铜太阳阶梯塔',
          status: 'PLACEHOLDER_EXPERIMENT_ONLY'
        }
      };
    }

    // Build zero-spoiler L2 hotspots
    for (let i = 0; i < ART_ZONE_IDS.length; i++) {
      const z = ART_ZONE_IDS[i];
      const rec = result.zones[z];
      if (!rec.interactionEligible && rec.renderedStage === 0) continue;
      result.hotspots.push({
        zoneId: z,
        renderedStage: rec.renderedStage,
        simStage: rec.simStage,
        playerLabel: rec.playerLabel
      });
    }

    // --- Step 5: Strict L3 / E0 Harbor Demo Entry Gate ---
    const blockedLeaks = [];
    for (let i = 0; i < ART_ZONE_IDS.length; i++) {
      const z = ART_ZONE_IDS[i];
      const rec = result.zones[z];
      if (!rec.unlocked) {
        blockedLeaks.push(`${z} 未解锁`);
      }
      if (zes[z] !== 2) {
        blockedLeaks.push(`zoneEraStyle.${z}=${zes[z]} !== 2（L3/E0 正例要求六区全部为青铜风格 2）`);
      }
      if (rec.renderedStage < 2) {
        blockedLeaks.push(`${z} 渲染态为 S${rec.renderedStage}（要求 S2）`);
      }
    }
    if (!hasHarborWharf) {
      blockedLeaks.push('缺少 buildingTiers.harbor_wharf（无河海货港，禁止播放装船演示）');
    }
    if (!hasSmelter) {
      blockedLeaks.push('缺少 buildingTiers.bronze_smelter（无青铜铸炉）');
    }
    if (result.conflicts.length > 0) {
      blockedLeaks.push(`存在 ${result.conflicts.length} 项结构依赖冲突`);
    }

    if (blockedLeaks.length === 0) {
      const isHc = result.isHandcrafted;
      result.verdict = isHc ? 'ALLOWED_HANDCRAFTED_DEMO_ONLY' : 'ALLOWED';
      result.canEnterL3 = true;
      result.canPlayHarborDemo = true;
      result.engineVerified = !isHc;

      result.l3Harbor = {
        allowed: true,
        canPlayHarborDemo: true,
        mode: isHc ? 'ALLOWED_HANDCRAFTED_DEMO_ONLY' : 'ALLOWED',
        camera: 'Cam_E0_Work_35mm / Cam_L3_35mm',
        demoModeTag: DEMO_POLICY.modeTag,
        demoClockPolicy: DEMO_POLICY.clockType,
        dockCargoTaskStatus: 'DEMO_ONLY_NO_SIM_TASK_FIELD',
        hasWharfImpliesShipping: false,
        playerHint: isHc
          ? '手填美术对照（仅动作演示 · 非引擎验证）'
          : '进入河港作业近景（动作演示 · 只读时钟）',
        debugReason: isHc
          ? '满足六区 S2 与样式 2，但样本来源为手填美术对照 (H04)，仅作演示参考，绝不宣称为模拟验证态。'
          : '满足六区全 S2、zoneEraStyle 全 2、含 harbor_wharf 与 bronze_smelter；允许进入 L3/E0 并由只读视图时钟驱动「动作演示」（快照不含货运任务字段）。',
        blockedLeaks: [],
        wonderPlaceholderNote: DEMO_POLICY.wonderPlaceholderNote
      };
    } else {
      result.verdict = 'L2_SAFE_FALLBACK';
      result.canEnterL3 = false;
      result.canPlayHarborDemo = false;
      result.engineVerified = !result.isHandcrafted;
      result.missingArtBacklog.push('L3_35MM_CLEAN_BASE_NO_WONDER_NO_SMELTER_NO_FARM_QUARRY');

      const riv = result.zones.river;
      result.l3Harbor = {
        allowed: false,
        canPlayHarborDemo: false,
        mode: 'SAFE_FALLBACK_L2_VERIFIED_STAY',
        camera: 'Cam_L2_42mm (Stay on verified L2)',
        demoModeTag: null,
        demoClockPolicy: null,
        dockCargoTaskStatus: hasHarborWharf
          ? 'BLOCKED_STAY_L2_DEMO_ONLY_NO_SIM_TASK_FIELD'
          : 'FORBIDDEN_NO_WHARF',
        hasWharfImpliesShipping: false,
        playerHint: !riv.unlocked
          ? null
          : (riv.simStage === 0
            ? '河岸尚未建设设施，保持全景视图'
            : '当前阶段保持同源 L2 全景视图（不可切入满建货港近景或播放装船）'),
        debugReason: `留在 L2 安全回退（阻止 ${blockedLeaks.length} 项泄露/未满足项）：${blockedLeaks.join('；')}。`,
        blockedLeaks,
        wonderPlaceholderNote: DEMO_POLICY.wonderPlaceholderNote
      };
    }

    return finalizeResult(result, snapshot, shaBefore);
  }

  /**
   * Convenience wrapper for evaluating a locked sample entry from e1_samples.json.
   * Automatically locks and verifies `sampleEntry.snapshotSha256` if present.
   */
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
      expectedSnapshotSha256: typeof sampleEntry.snapshotSha256 === 'string'
        ? sampleEntry.snapshotSha256
        : undefined
    };
    return evaluateSnapshot(sampleEntry.snapshot, meta);
  }

  /**
   * Read-only View-Layer Demo Session:
   * Manages camera view state and the "动作演示" demo clock without EVER mutating
   * the input snapshot or dispatching any simulation action.
   */
  function createReadOnlySession(snapshot, sampleMeta, cycleDurationSec) {
    const lockedSha = computeSnapshotSha256(snapshot);
    const lockedJson = stableStringify(snapshot);
    const frozenClone = makeFrozenCopy(snapshot);
    const duration = (typeof cycleDurationSec === 'number' && Number.isFinite(cycleDurationSec) && cycleDurationSec > 0)
      ? cycleDurationSec
      : 10.0;

    let gate = evaluateSnapshot(snapshot, sampleMeta);
    let activeCamera = gate.canRenderL2 ? 'L2' : 'BLOCKED';
    let demoClock = {
      modeTag: DEMO_POLICY.modeTag,
      timeSec: 0,
      cycleDurationSec: duration,
      playing: false,
      tickCount: 0,
      totalElapsedSec: 0
    };
    let simDispatchCount = 0;
    let cutCount = 0;
    let reloadCount = 0;

    function assertSnapshotImmutable() {
      const currentOriginalSha = computeSnapshotSha256(snapshot);
      const currentFrozenSha = computeSnapshotSha256(frozenClone);
      if (currentOriginalSha !== lockedSha || currentFrozenSha !== lockedSha) {
        throw new Error(`Snapshot immutability violated: locked=${lockedSha}, orig=${currentOriginalSha}, clone=${currentFrozenSha}`);
      }
      if (simDispatchCount !== 0) {
        throw new Error(`Simulation read-only violated: simDispatchCount=${simDispatchCount}`);
      }
      return currentOriginalSha;
    }

    return {
      getLockedSnapshotSha256: function () { return lockedSha; },
      getGateResult: function () { return gate; },
      getViewState: function () {
        const curSha = assertSnapshotImmutable();
        return {
          activeCamera,
          demoClock: Object.assign({}, demoClock),
          simDispatchCount,
          cutCount,
          reloadCount,
          snapshotSha256: curSha,
          snapshotUnchanged: curSha === lockedSha
        };
      },
      cutToHarborDemo: function () {
        cutCount += 1;
        const curSha = assertSnapshotImmutable();
        if (!gate.canEnterL3 || !gate.canPlayHarborDemo) {
          activeCamera = gate.canRenderL2 ? 'L2' : 'BLOCKED';
          demoClock.playing = false;
          demoClock.timeSec = 0;
          return {
            ok: false,
            activeCamera,
            verdict: gate.verdict,
            reason: gate.l3Harbor.debugReason,
            snapshotSha256: curSha,
            simDispatchCount
          };
        }
        activeCamera = 'L3_E0_HARBOR_DEMO';
        demoClock.playing = true;
        return {
          ok: true,
          activeCamera,
          verdict: gate.verdict,
          demoModeTag: DEMO_POLICY.modeTag,
          isHandcrafted: gate.isHandcrafted,
          snapshotSha256: curSha,
          simDispatchCount
        };
      },
      cutToL2: function () {
        cutCount += 1;
        const curSha = assertSnapshotImmutable();
        activeCamera = gate.canRenderL2 ? 'L2' : 'BLOCKED';
        demoClock.playing = false;
        return {
          ok: gate.canRenderL2,
          activeCamera,
          snapshotSha256: curSha,
          simDispatchCount
        };
      },
      tickDemoClock: function (dtSec) {
        const curSha = assertSnapshotImmutable();
        const dt = (typeof dtSec === 'number' && Number.isFinite(dtSec) && dtSec >= 0) ? dtSec : 0;
        if (!gate.canPlayHarborDemo) {
          demoClock.playing = false;
          demoClock.timeSec = 0;
          return {
            advanced: false,
            reason: 'Gate blocked harbor demo playback',
            timeSec: 0,
            snapshotSha256: curSha,
            simDispatchCount
          };
        }
        demoClock.playing = true;
        demoClock.tickCount += 1;
        demoClock.totalElapsedSec += dt;
        demoClock.timeSec = demoClock.totalElapsedSec % demoClock.cycleDurationSec;
        return {
          advanced: true,
          modeTag: DEMO_POLICY.modeTag,
          timeSec: demoClock.timeSec,
          tickCount: demoClock.tickCount,
          snapshotSha256: assertSnapshotImmutable(),
          simDispatchCount
        };
      },
      simulateReload: function () {
        reloadCount += 1;
        const reparsed = JSON.parse(lockedJson);
        const reparsedSha = computeSnapshotSha256(reparsed);
        if (reparsedSha !== lockedSha) {
          throw new Error(`Reload snapshot hash drift: ${lockedSha} !== ${reparsedSha}`);
        }
        gate = evaluateSnapshot(reparsed, sampleMeta);
        activeCamera = gate.canRenderL2 ? 'L2' : 'BLOCKED';
        demoClock.timeSec = 0;
        demoClock.playing = false;
        return {
          ok: true,
          reloadCount,
          verdict: gate.verdict,
          activeCamera,
          snapshotSha256Before: lockedSha,
          snapshotSha256After: assertSnapshotImmutable(),
          reloadedSha256: reparsedSha,
          simDispatchCount
        };
      },
      verifyIntegrity: function () {
        const curSha = assertSnapshotImmutable();
        return {
          ok: curSha === lockedSha && simDispatchCount === 0,
          lockedSnapshotSha256: lockedSha,
          currentSnapshotSha256: curSha,
          simDispatchCount
        };
      }
    };
  }

  return Object.freeze({
    GATE_VERSION,
    SIM_RELEASE_LABEL,
    SUPPORTED_SCHEMA_VERSIONS,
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
    makeFrozenCopy,
    evaluateSnapshot,
    evaluateSample,
    createReadOnlySession
  });
});
