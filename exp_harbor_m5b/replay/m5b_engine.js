/*
 * Starfire M5b — Unified 3-Camera Harbor Playback Engine (Canvas2D Mode D+ / Mode C & WebGL2 GL2)
 *
 * Unifies:
 *   - M5 Editorial Cut Schedules: B_tail_work (default: f060-095 Lookback -> f096-161 Work, 1 cut),
 *     Cut_B2 (f060-095 Lookback -> f096-143 Work -> f144-161 Shelter), Cut_A (legacy M3),
 *     plus manual f111-161 Cam_M4_Shelter selection (strictly disabled & zero-residual outside [111,161]).
 *   - M3c Mode D+ Scheduling: native async createImageBitmap shallow lookahead (la=2),
 *     in-flight pack coalescing, 8 retained *_static_shared terminal slices (0 duplicate packs),
 *     strict {cam, frame, epoch} cancellation & stale discard, Mode C baseline, & 404 loose-PNG fallback.
 *   - W2b / W3 / W3b Shared 3-Camera Wetness Layer: Linear Rec.709 wetness strictly inside A > 0,
 *     unified dry_time_min clock decoupled from action frame f (never reset on cut/pause/scrub),
 *     0 LSB zero-restore on S0_off / S1_dry / S4_dried, optional M1 zero-channel synced mask toggle.
 *   - On-Demand Shelter & Wetness Loading: 0 B of M4/M4b downloaded during B_tail_work;
 *     explicit Shelter reclamation & resident/reclaimed telemetry when leaving Shelter.
 *   - WebGL2 Shader Compositor (GL2): single unified 3-camera + live W3b wetness + 2-pass AA depth
 *     fragment shader eliminating main-thread readerGl.readPixels & CPU loops; honest upload/draw/fence
 *     timing (1x1 readPixels completion fence), VRAM tracking, & hardware/software GPU auto-detection.
 */
(function () {
  "use strict";

  const IMG_W = 1344;
  const IMG_H = 756;
  const DEPTH_STEP_M = 0.003;
  const ZTOL = 0.008;
  const TIE_BREAK_M = 0.0001;
  const MAX_PACK_BUFFERS = 3;

  // Exact IEC 61966-2-1 sRGB <-> Linear tables
  const SRGB_TO_LIN = new Float32Array(256);
  for (let i = 0; i < 256; i++) {
    const s = i / 255;
    SRGB_TO_LIN[i] = s <= 0.04045 ? s / 12.92 : Math.pow((s + 0.055) / 1.055, 2.4);
  }
  const LIN_TO_SRGB_4095 = new Uint8Array(4096);
  for (let i = 0; i < 4096; i++) {
    const x = i / 4095;
    const s = x <= 0.0031308 ? x * 12.92 : 1.055 * Math.pow(x, 1 / 2.4) - 0.055;
    LIN_TO_SRGB_4095[i] = Math.max(0, Math.min(255, Math.round(s * 255)));
  }
  function linToU8Lut4095(v) {
    return LIN_TO_SRGB_4095[Math.max(0, Math.min(4095, (v * 4095 + 0.5) | 0))];
  }
  function linToU8Exact(v) {
    const c = v <= 0 ? 0 : (v >= 1 ? 1 : v);
    const s = c <= 0.0031308 ? c * 12.92 : 1.055 * Math.pow(c, 1 / 2.4) - 0.055;
    // Match numpy rint (round half to even) for strict 0-LSB parity against M4b & W3b Python refs
    const x = s * 255;
    const fl = Math.floor(x);
    const frac = x - fl;
    let r;
    if (frac > 0.5) r = fl + 1;
    else if (frac < 0.5) r = fl;
    else r = (fl & 1) === 0 ? fl : fl + 1;
    return r < 0 ? 0 : (r > 255 ? 255 : r);
  }
  function smoothstep(e0, e1, x) {
    const t = Math.max(0, Math.min(1, (x - e0) / Math.max(e1 - e0, 1e-6)));
    return t * t * (3 - 2 * t);
  }
  function pad3(n) { return String(n).padStart(3, "0"); }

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

  function fillAAFringeDepth(zIn, rgbaData, w, h, neighbor8, alphaMinExclusive) {
    const z = new Float32Array(zIn);
    const tmp = new Float32Array(w * h);
    const aMin = alphaMinExclusive || 0;
    for (let pass = 0; pass < 2; pass++) {
      let changed = false;
      tmp.set(z);
      for (let y = 0; y < h; y++) {
        const row = y * w;
        for (let x = 0; x < w; x++) {
          const i = row + x;
          if (rgbaData[i * 4 + 3] <= aMin || Number.isFinite(z[i])) continue;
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

  // Exact W2b / W3 / W3b Linear Rec.709 wetness applied to static plate inside surface ROI (A > 0)
  function applySurfaceWetnessCpu(dstU8, dstLin, baseU8, roi, maskU8, isL8Const, constRgbU8, mat, rainWetness, dryTimeMin) {
    const [rx0, ry0, rw, rh] = roi;
    const rain = Math.max(0, Math.min(1, rainWetness));
    const tNorm = Math.max(0, Math.min(1, dryTimeMin / 90));
    if (rain <= 1e-6 || tNorm >= 1) return;
    const endFade = 1 - smoothstep(0.92, 1.0, tNorm);
    const capBase = mat.capacity_base;
    const capScale = mat.capacity_retain_scale;
    const frontW = mat.front_width;
    const evapBudget = tNorm * mat.evap_rate;
    const wetDarkMax = mat.wet_darken_max;
    const pudExtra = mat.puddle_extra_darken;
    const satBoost = mat.sat_boost;
    const rimDark = mat.capillary_rim_darken;
    const cR = mat.cool_sky_tint[0], cG = mat.cool_sky_tint[1], cB = mat.cool_sky_tint[2];
    const shGuard = mat.shadow_floor_guard;
    const crConst = constRgbU8 ? constRgbU8[0] / 255 : 0;
    const cgConst = constRgbU8 ? constRgbU8[1] / 255 : 1;
    const cbConst = constRgbU8 ? constRgbU8[2] / 255 : 1;

    for (let y = 0; y < rh; y++) {
      const gyRow = (ry0 + y) * IMG_W + rx0;
      const mRow = y * rw;
      for (let x = 0; x < rw; x++) {
        const mi = mRow + x;
        const aU8 = isL8Const ? maskU8[mi] : maskU8[mi * 4 + 3];
        if (aU8 === 0) continue;
        const A = aU8 / 255;
        let ponding, edgeDrain, sunExp;
        if (isL8Const) {
          ponding = crConst; edgeDrain = cgConst; sunExp = cbConst;
        } else {
          const m4 = mi * 4;
          ponding = maskU8[m4] / 255;
          edgeDrain = maskU8[m4 + 1] / 255;
          sunExp = maskU8[m4 + 2] / 255;
        }
        let retain = 0.56 * ponding + 0.34 * (1 - sunExp) + 0.14 * edgeDrain * ponding;
        if (retain < 0) retain = 0; else if (retain > 1) retain = 1;
        const capacity = capBase + capScale * retain;
        const dryFront = smoothstep(0, frontW, capacity - evapBudget);
        let wetInit = 0.46 + 0.54 * (0.72 * ponding + 0.28 * (1 - sunExp)) * (0.50 + 0.50 * edgeDrain);
        if (wetInit < 0) wetInit = 0; else if (wetInit > 1) wetInit = 1;
        let W = rain * wetInit * dryFront * endFade;
        if (W < 0) W = 0; else if (W > 1) W = 1;

        const gi = gyRow + x;
        const b4 = gi * 4;
        const br = SRGB_TO_LIN[baseU8[b4]];
        const bg = SRGB_TO_LIN[baseU8[b4 + 1]];
        const bb = SRGB_TO_LIN[baseU8[b4 + 2]];
        const lumB = 0.2126 * br + 0.7152 * bg + 0.0722 * bb;
        const sGuard = shGuard + (1 - shGuard) * Math.max(0, Math.min(1, lumB / 0.14));
        const dW = (W - 0.38) / 0.16;
        const rim = Math.exp(-0.5 * dW * dW) * smoothstep(0.05, 0.22, W) * (1 - smoothstep(0.68, 0.90, W));
        const puddleFilm = smoothstep(0.48, 0.88, W) * smoothstep(0.42, 0.85, ponding);
        const wetDarken = (wetDarkMax * W + pudExtra * puddleFilm + rimDark * rim) * sGuard;
        const atten = Math.max(0.14, Math.min(1.0, 1.0 - wetDarken));
        const sat = 1.0 + satBoost * W * (1.0 - 0.35 * puddleFilm);
        const tintW = 0.35 * W + 0.45 * puddleFilm;
        const tR = (1 - tintW) + cR * tintW;
        const tG = (1 - tintW) + cG * tintW;
        const tB = (1 - tintW) + cB * tintW;

        let cwR = (lumB + (br - lumB) * sat) * atten * tR;
        let cwG = (lumB + (bg - lumB) * sat) * atten * tG;
        let cwB = (lumB + (bb - lumB) * sat) * atten * tB;
        cwR = cwR < 0 ? 0 : (cwR > 1 ? 1 : cwR);
        cwG = cwG < 0 ? 0 : (cwG > 1 ? 1 : cwG);
        cwB = cwB < 0 ? 0 : (cwB > 1 ? 1 : cwB);

        const outR = br * (1 - A) + cwR * A;
        const outG = bg * (1 - A) + cwG * A;
        const outB = bb * (1 - A) + cwB * A;

        // Quantize wetted static plate sRGB u8 identically to W2b/W3/W3b Python reference
        const uR = linToU8Exact(outR);
        const uG = linToU8Exact(outG);
        const uB = linToU8Exact(outB);
        dstU8[b4] = uR; dstU8[b4 + 1] = uG; dstU8[b4 + 2] = uB; dstU8[b4 + 3] = 255;
        const p3 = gi * 3;
        dstLin[p3] = SRGB_TO_LIN[uR];
        dstLin[p3 + 1] = SRGB_TO_LIN[uG];
        dstLin[p3 + 2] = SRGB_TO_LIN[uB];
      }
    }
  }

  // ===========================================================================
  // UNIFIED 3-CAMERA + W3b WETNESS WEBGL2 SHADER (15 texture units <= 16 min!)
  // ===========================================================================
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
  uniform sampler2D uWetStone, uWetWood;

  uniform ivec2 uRes;
  uniform ivec4 uDeckRoi, uWaterRoi, uShipRoi, uWorkerRoi, uCrateRoi;
  uniform ivec4 uWetStoneRoi, uWetWoodRoi;
  uniform int uCamKind; // 0=Work, 1=Lookback, 2=Shelter
  uniform int uEnableBg, uEnableWet, uEnableDeck, uEnableWater, uEnableShip, uEnableWorker, uEnableCrate;
  uniform int uDeckMode, uNeighbor8, uWoodUseConstRgb;
  uniform float uAaAlphaMin;
  uniform vec3 uDeckTint, uShadowFloor, uWoodConstRgb;

  // Wetness uniforms (shared weather clock + stone/wood material params)
  uniform float uRainWetness, uDryTimeMin;
  uniform vec4 uStoneP0; // capacity_base, capacity_retain_scale, front_width, evap_rate
  uniform vec4 uStoneP1; // wet_darken_max, puddle_extra_darken, sat_boost, capillary_rim_darken
  uniform vec4 uStoneP2; // cool_sky_tint.rgb, shadow_floor_guard
  uniform vec4 uWoodP0;
  uniform vec4 uWoodP1;
  uniform vec4 uWoodP2;

  float srgbToLinCh(float s) { return s <= 0.04045 ? (s / 12.92) : pow((s + 0.055) / 1.055, 2.4); }
  vec3 srgbToLin(vec3 c) { return vec3(srgbToLinCh(c.r), srgbToLinCh(c.g), srgbToLinCh(c.b)); }
  float linToSrgbCh(float x) {
    float c = clamp(x, 0.0, 1.0);
    return c <= 0.0031308 ? (c * 12.92) : (1.055 * pow(max(c, 1e-12), 1.0 / 2.4) - 0.055);
  }
  vec3 linToSrgb(vec3 c) { return vec3(linToSrgbCh(c.r), linToSrgbCh(c.g), linToSrgbCh(c.b)); }

  vec3 applySurfaceWet(vec3 baseLin, vec4 m, vec4 p0, vec4 p1, vec4 p2) {
    float A = m.a;
    if (A <= 0.0) return baseLin;
    float tNorm = clamp(uDryTimeMin / 90.0, 0.0, 1.0);
    float endFade = 1.0 - smoothstep(0.92, 1.0, tNorm);
    float ponding = m.r;
    float edgeDrain = m.g;
    float sunExp = m.b;
    float retain = clamp(0.56 * ponding + 0.34 * (1.0 - sunExp) + 0.14 * edgeDrain * ponding, 0.0, 1.0);
    float capacity = p0.x + p0.y * retain;
    float evapBudget = tNorm * p0.w;
    float dryFront = smoothstep(0.0, p0.z, capacity - evapBudget);
    float wetInit = clamp(0.46 + 0.54 * (0.72 * ponding + 0.28 * (1.0 - sunExp)) * (0.50 + 0.50 * edgeDrain), 0.0, 1.0);
    float W = clamp(uRainWetness * wetInit * dryFront * endFade, 0.0, 1.0);

    float lumB = dot(baseLin, vec3(0.2126, 0.7152, 0.0722));
    float sGuard = p2.w + (1.0 - p2.w) * clamp(lumB / 0.14, 0.0, 1.0);
    float dW = (W - 0.38) / 0.16;
    float rim = exp(-0.5 * dW * dW) * smoothstep(0.05, 0.22, W) * (1.0 - smoothstep(0.68, 0.90, W));
    float puddleFilm = smoothstep(0.48, 0.88, W) * smoothstep(0.42, 0.85, ponding);
    float wetDarken = (p1.x * W + p1.y * puddleFilm + p1.w * rim) * sGuard;
    float atten = clamp(1.0 - wetDarken, 0.14, 1.0);
    float sat = 1.0 + p1.z * W * (1.0 - 0.35 * puddleFilm);
    float tintW = 0.35 * W + 0.45 * puddleFilm;
    vec3 wetTint = mix(vec3(1.0), p2.rgb, tintW);
    vec3 cWet = clamp((vec3(lumB) + (baseLin - vec3(lumB)) * sat) * atten * wetTint, 0.0, 1.0);
    return mix(baseLin, cWet, A);
  }

  float decodeZ(sampler2D rg16Tex, ivec2 q) {
    vec4 t = texelFetch(rg16Tex, q, 0);
    float u16 = floor(t.r * 255.0 + 0.5) * 256.0 + floor(t.g * 255.0 + 0.5);
    return u16 > 0.5 ? (u16 * 0.003) : 1e9;
  }
  float pass1Z(sampler2D rgbaTex, sampler2D rg16Tex, ivec2 q, ivec2 sz, bool n8) {
    float z0 = decodeZ(rg16Tex, q);
    if (z0 < 1e8) return z0;
    if (texelFetch(rgbaTex, q, 0).a <= uAaAlphaMin) return 1e9;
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
    if (texelFetch(rgbaTex, q, 0).a <= uAaAlphaMin) return 1e9;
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

  bool inRoi(ivec2 p, ivec4 r) {
    return p.x >= r.x && p.y >= r.y && p.x < r.x + r.z && p.y < r.y + r.w;
  }

  void main() {
    ivec2 p = ivec2(int(gl_FragCoord.x), uRes.y - 1 - int(gl_FragCoord.y));
    vec3 plateSrgb = (uEnableBg != 0) ? texelFetch(uPlate, p, 0).rgb : vec3(0.0);

    bool wetOn = (uEnableBg != 0 && uEnableWet != 0 && uRainWetness > 1e-6 && uDryTimeMin < 90.0);
    bool inWetS = wetOn && inRoi(p, uWetStoneRoi);
    bool inWetW = wetOn && inRoi(p, uWetWoodRoi);
    bool inDeck = (uEnableDeck != 0) && inRoi(p, uDeckRoi);
    bool inWater = (uEnableWater != 0 && uEnableShip != 0) && inRoi(p, uWaterRoi);
    bool inShip = (uEnableShip != 0) && inRoi(p, uShipRoi);
    bool inWorker = (uEnableWorker != 0) && inRoi(p, uWorkerRoi);
    bool inCrate = (uEnableCrate != 0) && inRoi(p, uCrateRoi);

    if (!(inWetS || inWetW || inDeck || inWater || inShip || inWorker || inCrate)) {
      fragColor = vec4(plateSrgb, 1.0);
      return;
    }

    vec3 col = srgbToLin(plateSrgb);

    // Layer 0: Static Wetness (strictly inside surface ROI where mask.a > 0)
    if (inWetS) {
      vec4 ms = texelFetch(uWetStone, p - uWetStoneRoi.xy, 0);
      if (ms.a > 0.0) col = applySurfaceWet(col, ms, uStoneP0, uStoneP1, uStoneP2);
    }
    if (inWetW) {
      vec4 mw = texelFetch(uWetWood, p - uWetWoodRoi.xy, 0);
      if (uWoodUseConstRgb != 0) {
        if (mw.r > 0.0) col = applySurfaceWet(col, vec4(uWoodConstRgb, mw.r), uWoodP0, uWoodP1, uWoodP2);
      } else if (mw.a > 0.0) {
        col = applySurfaceWet(col, mw, uWoodP0, uWoodP1, uWoodP2);
      }
    }

    if (uCamKind == 2) {
      // Cam_M4_Shelter exact order: plate+wet -> water_b -> deck_shadow_c -> depth-sorted actors
      if (inWater) {
        vec4 wr = texelFetch(uWaterRgba, p - uWaterRoi.xy, 0);
        if (wr.a > 0.0) col = col * (1.0 - wr.a) + srgbToLin(wr.rgb) * wr.a;
      }
      if (inDeck) {
        vec4 sr = texelFetch(uDeckAlpha, p - uDeckRoi.xy, 0);
        if (sr.a > 0.0) col = col * (1.0 - sr.a) + srgbToLin(sr.rgb) * sr.a;
      }
    } else {
      // Cam_E0_Work & Cam_M1_Lookback exact order: plate+wet -> T3 deck shadow -> water_V2 -> depth-sorted actors
      if (inDeck) {
        if (texelFetch(uDeckMask, p, 0).r > 0.5 && texelFetch(uShadowMask, p, 0).r <= 0.5) {
          float a = texelFetch(uDeckAlpha, p - uDeckRoi.xy, 0).r;
          if (a > 0.0) col = col * (1.0 - a) + ((uDeckMode == 1) ? (col * uDeckTint) : uShadowFloor) * a;
        }
      }
      if (inWater) {
        if (texelFetch(uWaterMask, p, 0).r > 0.5) {
          vec4 wr = texelFetch(uWaterRgba, p - uWaterRoi.xy, 0);
          if (wr.a > 0.0) col = col * (1.0 - wr.a) + srgbToLin(wr.rgb) * wr.a;
        }
      }
    }

    if (inShip || inWorker || inCrate) {
      float sZ = decodeZ(uStaticRg16, p);
      bool n8 = (uNeighbor8 != 0);
      float k0 = 1e9, k1 = 1e9, k2 = 1e9;
      vec4 c0 = vec4(0.0), c1 = vec4(0.0), c2 = vec4(0.0);
      if (inShip) sampleActor(1, uShipRgba, uShipRg16, uShipRoi, p, sZ, 2.0, n8, k0, c0);
      if (inWorker) sampleActor(1, uWorkerRgba, uWorkerRg16, uWorkerRoi, p, sZ, 1.0, n8, k1, c1);
      if (inCrate) sampleActor(1, uCrateRgba, uCrateRg16, uCrateRoi, p, sZ, 0.0, n8, k2, c2);
      if (c0.a > 0.0 || c1.a > 0.0 || c2.a > 0.0) {
        float kt; vec4 ct;
        if (k0 > k1) { kt = k0; k0 = k1; k1 = kt; ct = c0; c0 = c1; c1 = ct; }
        if (k1 > k2) { kt = k1; k1 = k2; k2 = kt; ct = c1; c1 = c2; c2 = ct; }
        if (k0 > k1) { kt = k0; k0 = k1; k1 = kt; ct = c0; c0 = c1; c1 = ct; }
        vec3 fg = vec3(0.0); float tr = 1.0;
        if (c0.a > 0.0) { fg += (tr * c0.a) * c0.rgb; tr *= (1.0 - c0.a); }
        if (c1.a > 0.0) { fg += (tr * c1.a) * c1.rgb; tr *= (1.0 - c1.a); }
        if (c2.a > 0.0) { fg += (tr * c2.a) * c2.rgb; tr *= (1.0 - c2.a); }
        col = fg + tr * col;
      }
    }
    fragColor = vec4(linToSrgb(col), 1.0);
  }`;

  window.createM5bEngine = function createM5bEngine(opts) {
    const IDX = window.__M3B_INDEX__ || window.__M3B_ASSET_INDEX__;
    const PACK_IDX = window.__M3B_PACK_C_INDEX__ || null;
    const CFG = window.__M5B_CONFIG__;
    const GATE = window.STARFIRE_E2_STATE_GATE || null;
    if (!IDX || !CFG) throw new Error("Missing __M3B_INDEX__ or __M5B_CONFIG__");

    const { canvas2d, canvasGl, blockedBanner, blockedMeta, onHudUpdate } = opts;
    const params = new URLSearchParams(location.search);

    const bases = {
      m3RuntimeBase: new URL(params.get("runtimeBase") || CFG.upstreamPaths.m3RuntimeBase, location.href).href,
      m3bPackBase: new URL(params.get("packBase") || CFG.upstreamPaths.m3bPackBase, location.href).href,
      m4StaticBase: new URL(params.get("m4StaticBase") || CFG.upstreamPaths.m4StaticBase, location.href).href,
      m4bRuntimeBase: new URL(params.get("m4bRuntimeBase") || CFG.upstreamPaths.m4bRuntimeBase, location.href).href,
      w2bBase: new URL(params.get("w2bBase") || CFG.upstreamPaths.w2bBase, location.href).href,
      w3Base: new URL(params.get("w3Base") || CFG.upstreamPaths.w3Base, location.href).href,
      w3bBase: new URL(params.get("w3bBase") || CFG.upstreamPaths.w3bBase, location.href).href,
    };

    const F_MIN = CFG.worldFrameMin; // 60
    const F_MAX = CFG.worldFrameMax; // 161
    const SH_MIN = CFG.shelterFrameRange[0]; // 111
    const SH_MAX = CFG.shelterFrameRange[1]; // 161
    const LANDING_F = CFG.landingFrame; // 136

    const budgetMiB = Number(params.get("budgetMiB")) || 96;
    const budgetBytes = Math.round(budgetMiB * 1048576);
    const lookaheadFrames = params.has("lookahead") ? Math.max(0, Math.min(4, Number(params.get("lookahead")))) : 2;
    const prefetchEnabledParam = params.get("prefetch") !== "0";
    const forceNoGl = params.get("forceNoWebGL2") === "1";

    // Canvas2D & straight-alpha reader
    const ctx2d = canvas2d.getContext("2d", { willReadFrequently: true });
    const readerCanvas = document.createElement("canvas");
    readerCanvas.width = 2; readerCanvas.height = 2;
    let readerGl = null, readerTex = null, readerFbo = null;
    try {
      readerGl = readerCanvas.getContext("webgl2", { premultipliedAlpha: false, preserveDrawingBuffer: false });
      if (readerGl) { readerTex = readerGl.createTexture(); readerFbo = readerGl.createFramebuffer(); }
    } catch (_) { readerGl = null; }
    const c2dScratch = document.createElement("canvas");
    const c2dScratchCtx = c2dScratch.getContext("2d", { willReadFrequently: true });
    const scratchLinBuf = new Float32Array(IMG_W * IMG_H * 3);
    const scratchImgData = ctx2d.createImageData(IMG_W, IMG_H);

    // WebGL2 compositor context + GPU hardware/software capability detection
    const gl = forceNoGl ? null : canvasGl.getContext("webgl2", {
      antialias: false, alpha: false, depth: false, stencil: false,
      premultipliedAlpha: false, preserveDrawingBuffer: true,
    });
    let glProg = null, glVao = null, glLocs = {}, dummyTex = null;
    const fencePx = new Uint8Array(4);
    const glInfo = {
      available: false,
      unmaskedVendor: "N/A",
      unmaskedRenderer: "N/A",
      isSoftwareRenderer: true,
      maxTextureUnits: 0,
      recommendedRenderer: "canvas2d",
      fallbackReason: null,
    };

    const webgl2Available = (() => {
      if (!gl) { glInfo.fallbackReason = forceNoGl ? "forced_no_webgl2" : "context_unavailable"; return false; }
      const dbg = gl.getExtension("WEBGL_debug_renderer_info");
      glInfo.unmaskedVendor = dbg ? String(gl.getParameter(dbg.UNMASKED_VENDOR_WEBGL) || "unknown") : String(gl.getParameter(gl.VENDOR) || "unknown");
      glInfo.unmaskedRenderer = dbg ? String(gl.getParameter(dbg.UNMASKED_RENDERER_WEBGL) || "unknown") : String(gl.getParameter(gl.RENDERER) || "unknown");
      glInfo.maxTextureUnits = Number(gl.getParameter(gl.MAX_TEXTURE_IMAGE_UNITS) || 0);
      glInfo.isSoftwareRenderer = /swiftshader|llvmpipe|softpipe|microsoft basic render|mesa.*offscreen|software/i.test(glInfo.unmaskedRenderer + " " + glInfo.unmaskedVendor);
      glInfo.recommendedRenderer = glInfo.isSoftwareRenderer ? "canvas2d" : "webgl2";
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
        const uNames = [
          "uPlate","uStaticRg16","uDeckMask","uShadowMask","uWaterMask",
          "uDeckAlpha","uWaterRgba","uShipRgba","uShipRg16","uWorkerRgba","uWorkerRg16","uCrateRgba","uCrateRg16",
          "uWetStone","uWetWood",
          "uRes","uDeckRoi","uWaterRoi","uShipRoi","uWorkerRoi","uCrateRoi","uWetStoneRoi","uWetWoodRoi",
          "uCamKind","uEnableBg","uEnableWet","uEnableDeck","uEnableWater","uEnableShip","uEnableWorker","uEnableCrate",
          "uDeckMode","uNeighbor8","uWoodUseConstRgb","uAaAlphaMin","uDeckTint","uShadowFloor","uWoodConstRgb",
          "uRainWetness","uDryTimeMin","uStoneP0","uStoneP1","uStoneP2","uWoodP0","uWoodP1","uWoodP2",
        ];
        for (const u of uNames) glLocs[u] = gl.getUniformLocation(glProg, u);
        dummyTex = gl.createTexture();
        gl.bindTexture(gl.TEXTURE_2D, dummyTex);
        gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA8, 1, 1, 0, gl.RGBA, gl.UNSIGNED_BYTE, new Uint8Array([0, 0, 0, 0]));
        gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.NEAREST);
        gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.NEAREST);
        gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
        gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
        glInfo.available = true;
        return true;
      } catch (e) {
        glInfo.fallbackReason = String(e); glProg = null; return false;
      }
    })();

    // Synchronous E2 State Gate resolution BEFORE any network request!
    const sampleRegistry = GATE ? GATE.buildSampleRegistry(CFG.e2Samples) : null;
    function evalSampleGate(hasParam, rawParam) {
      if (GATE && sampleRegistry) {
        const res = GATE.resolveSampleSelection({ registry: sampleRegistry, hasParam, rawParam });
        return {
          allowed: !!res.gate.canPlayHarborDemo,
          verdict: res.gate.verdict,
          sampleId: hasParam ? String(rawParam ?? "") : "C13_wonder_100pct_complete",
          reason: res.gate.sceneGuard.reason || res.gate.l3Harbor.debugReason || res.gate.verdict,
          simDispatch: res.gate.simDispatchCount || 0,
        };
      }
      const sid = hasParam ? String(rawParam ?? "") : "C13_wonder_100pct_complete";
      const ok = sid === "C13_wonder_100pct_complete";
      return {
        allowed: ok,
        verdict: ok ? "ALLOWED" : (sid === "C01_river_locked_s0" ? "BLOCKED_RIVER_LOCKED_S0" : "REJECT_UNKNOWN_SAMPLE_ID"),
        sampleId: sid,
        reason: ok ? "OK" : `Blocked sample=${sid}`,
        simDispatch: 0,
      };
    }

    const initGate = evalSampleGate(params.has("sample"), params.get("sample"));

    function getCutCamera(cutId, f) {
      const cut = CFG.cuts[cutId] || CFG.cuts.B_tail_work;
      for (const seg of cut.segments) {
        if (f >= seg.start && f <= seg.end) return seg.camera;
      }
      return cut.segments[cut.segments.length - 1].camera;
    }

    const reqCut = CFG.cuts[params.get("cut")] ? params.get("cut") : "B_tail_work";
    const initFrame = (() => {
      const qf = params.get("frame");
      if (qf !== null) {
        const n = Number(qf);
        if (Number.isInteger(n) && n >= F_MIN && n <= F_MAX) return n;
      }
      return 60;
    })();
    const reqCam = params.get("cam");
    let initCam = (reqCam === "Cam_E0_Work" || reqCam === "Cam_M1_Lookback" || reqCam === "Cam_M4_Shelter")
      ? reqCam
      : getCutCamera(reqCut, initFrame);
    let initManualCam = !!reqCam;
    if (initCam === "Cam_M4_Shelter" && (initFrame < SH_MIN || initFrame > SH_MAX)) {
      initCam = getCutCamera(reqCut, initFrame);
      initManualCam = false;
    }

    const reqSched = (params.get("mode") || "D+").toUpperCase();
    const initScheduleMode = (reqSched === "C") ? "C" : "D+";
    const reqRend = (params.get("renderer") || "auto").toLowerCase();
    const initRenderer = (reqRend === "webgl2" && webgl2Available)
      ? "webgl2"
      : (reqRend === "canvas2d" ? "canvas2d" : (webgl2Available && !glInfo.isSoftwareRenderer ? "webgl2" : "canvas2d"));

    // Parse initial weather preset / custom dry_time_min
    const reqWeather = params.get("weather") || "S0_off";
    const presetMap = new Map(CFG.weathering.presets.map((p) => [p.id, p]));
    const initPresetObj = presetMap.get(reqWeather) || presetMap.get("S0_off");
    const initDryTime = params.has("dryMin") ? Math.max(0, Math.min(90, Number(params.get("dryMin")))) : initPresetObj.dry_time_min;
    const initWetEnabled = params.has("dryMin") ? true : !!initPresetObj.enabled;
    const initRainWet = params.has("dryMin") ? 1.0 : Number(initPresetObj.rain_wetness);

    const state = {
      cutId: reqCut,                 // "B_tail_work" | "Cut_B2" | "Cut_A"
      manualCamera: initManualCam,
      camera: initCam,               // "Cam_E0_Work" | "Cam_M1_Lookback" | "Cam_M4_Shelter"
      scheduleMode: initScheduleMode,// "D+" | "C"
      rendererPolicy: reqRend === "auto" ? "auto" : initRenderer,
      renderer: initRenderer,        // "canvas2d" | "webgl2"
      buildState: initGate.sampleId,
      gateAllowed: initGate.allowed,
      gateVerdict: initGate.verdict,
      gateReason: initGate.reason,
      worldFrame: initFrame,
      lastDirection: 1,
      playing: false,
      shipmentCount: 0,
      shipmentArmed: true,
      simDispatch: 0,
      // Unified decoupled weather clock
      weatherPreset: params.has("dryMin") ? "custom" : initPresetObj.id,
      wetEnabled: initWetEnabled,
      rainWetness: initRainWet,
      dryTimeMin: initDryTime,
      m1SyncedMask: params.get("m1Sync") === "1",
      layers: { bg: true, wetness: true, shadow: true, water: true, ship: true, worker: true, crate: true },
      pureMode: false,
      ready: false,
      coldLoadMs: 0,
      lastRenderMs: 0,
      lastSwitchMs: 0,
      lastCommittedCamera: null,
      lastCommittedFrame: null,
    };

    let glDirtyKey = null;
    let prevGlDirtyRect = [0, 0, IMG_W, IMG_H];

    function clearBothCanvases() {
      ctx2d.clearRect(0, 0, IMG_W, IMG_H);
      glDirtyKey = null;
      if (gl) {
        gl.disable(gl.SCISSOR_TEST);
        gl.viewport(0, 0, IMG_W, IMG_H);
        gl.clearColor(0, 0, 0, 1);
        gl.clear(gl.COLOR_BUFFER_BIT);
      }
    }
    if (!state.gateAllowed) {
      clearBothCanvases();
      blockedBanner.style.display = "flex";
      blockedMeta.textContent = `sample=${state.buildState} | verdict=${state.gateVerdict} | simDispatch=0 | zero_built_flash=true | prefetch=0`;
    }

    // =========================================================================
    // HONEST TELEMETRY (CPU + Staging + PackBuf + GPU VRAM + Shelter + Wetness)
    // =========================================================================
    const telemetry = {
      budgetMiB,
      lookaheadFrames,
      networkRequestsTotal: 0,
      networkRequestsPrefetch: 0,
      networkBytesTotal: 0,
      networkBytesForeground: 0,
      networkBytesPrefetch: 0,
      wetnessNetworkRequests: 0,
      wetnessNetworkBytes: 0,
      shelterNetworkRequests: 0,
      shelterNetworkBytes: 0,
      shelterResidentCpuBytes: 0,
      shelterResidentGpuBytes: 0,
      shelterResidentPeakBytes: 0,
      shelterReclaimedBytesTotal: 0,
      shelterBlockedOutOfRangeCount: 0,
      packFetchCount: 0,
      packUniqueCount: 0,
      packDuplicateFetchCount: 0,
      packDuplicateBytes: 0,
      inFlightPackCoalescedCount: 0,
      packFallbackCount: 0,
      packEvictionCount: 0,
      cpuStaticBytesCurrent: 0,
      cpuDynamicBytesCurrent: 0,
      cpuWetnessBytesCurrent: 0,
      cpuDecodedBytesCurrent: 0,
      cpuDecodedBytesPeak: 0,
      inFlightStagingBytesCurrent: 0,
      inFlightStagingBytesPeak: 0,
      packBufferBytesCurrent: 0,
      packBufferBytesPeak: 0,
      simultaneousCpuMemoryBytesCurrent: 0,
      simultaneousCpuMemoryBytesPeak: 0,
      gpuStaticBytesCurrent: 0,
      gpuDynamicBytesCurrent: 0,
      gpuWetnessBytesCurrent: 0,
      gpuTextureBytesCurrent: 0,
      gpuTextureBytesPeak: 0,
      simultaneousTotalMemoryBytesCurrent: 0,
      simultaneousTotalMemoryBytesPeak: 0,
      cpuEvictionCount: 0,
      cpuEvictedBytesTotal: 0,
      gpuEvictionCount: 0,
      gpuEvictedBytesTotal: 0,
      cancelledJobsCount: 0,
      staleDiscardedCount: 0,
      lookaheadHits: 0,
      foregroundMisses: 0,
      glUploadCount: 0,
      lastPhaseMs: {
        packFetchMs: 0, packUnpackMs: 0, decodeReadyMs: 0,
        compositeMs: 0, putImageMs: 0,
        glUploadMs: 0, glDrawSubmitMs: 0, glFenceMs: 0,
        totalCommitMs: 0, fromLookaheadHit: false,
      },
      packFetchLog: [],
    };

    const seenPackIds = new Set();
    const packFetchCounts = new Map();

    // Caches
    const staticCpuCache = new Map();    // cam -> { cfg, plateU8, plateLin, statZ, deckAllowed, waterAllowed, wetKey, wetPlateU8, wetPlateLin, shipObj?, bytes }
    const dynCpuCache = new Map();       // key -> { kind, cam, frames:Set, w, h, data/rgba/zFill, bytes, lastUsedSeq, pinned }
    const wetnessCpuCache = new Map();   // url -> { cam, surface, w, h, isL8, data, bytes }
    const staticGpuCache = new Map();    // cam -> { cfg, plate, statRg16, deckMask, shadowMask, waterMask, shipRgba?, shipRg16?, bytes }
    const dynGpuCache = new Map();       // key -> { kind, cam, frames:Set, tex, w, h, bytes, lastUsedSeq, pinned }
    const wetnessGpuCache = new Map();   // url -> { cam, surface, tex, w, h, bytes }

    const packBufferCache = new Map();
    const inFlightPacks = new Map();
    const failedPacks = new Set();
    const inFlightFetches = new Map();
    const inFlightDecodes = new Map();
    const sharedEndPoseSlices = new Map();
    const asyncBitmapCache = new Map();  // key -> { promise, bm, bytes, cam, frame, epoch, cancelled }

    let navEpoch = 1;
    let validStreamEpoch = 1;
    let lruSeq = 0;
    let injectedDelayRule = null;
    let dirtyCanvasKey = null;
    let prevDirtyRect = [0, 0, IMG_W, IMG_H];

    function isWetActive() {
      return !!(state.wetEnabled && state.layers.wetness && state.rainWetness > 1e-6 && state.dryTimeMin < 90.0);
    }
    function isShelterAllowedAt(f) {
      return f >= SH_MIN && f <= SH_MAX;
    }
    function weatherCacheKey(cam) {
      if (!isWetActive()) return "dry";
      return `wet:${state.rainWetness.toFixed(4)}:${state.dryTimeMin.toFixed(3)}:${cam === "Cam_M1_Lookback" ? (state.m1SyncedMask ? "sync" : "w3") : "std"}`;
    }

    function updateMemoryTelemetry() {
      let cSt = 0, cDyn = 0, cWet = 0, shCpu = 0;
      for (const [cam, v] of staticCpuCache.entries()) {
        const b = v.bytes + (v.wetBytes || 0);
        cSt += b;
        if (cam === "Cam_M4_Shelter") shCpu += b;
      }
      for (const v of dynCpuCache.values()) {
        cDyn += v.bytes;
        if (v.cam === "Cam_M4_Shelter") shCpu += v.bytes;
      }
      for (const v of wetnessCpuCache.values()) {
        cWet += v.bytes;
        if (v.cam === "Cam_M4_Shelter") shCpu += v.bytes;
      }

      let stg = 0;
      for (const ab of asyncBitmapCache.values()) stg += ab.bytes;

      let pBuf = 0;
      for (const v of packBufferCache.values()) pBuf += v.totalBytes;
      for (const sl of sharedEndPoseSlices.values()) pBuf += sl.byteLength;

      let gSt = 0, gDyn = 0, gWet = 0, shGpu = 0;
      for (const [cam, v] of staticGpuCache.entries()) {
        gSt += v.bytes;
        if (cam === "Cam_M4_Shelter") shGpu += v.bytes;
      }
      for (const v of dynGpuCache.values()) {
        gDyn += v.bytes;
        if (v.cam === "Cam_M4_Shelter") shGpu += v.bytes;
      }
      for (const v of wetnessGpuCache.values()) {
        gWet += v.bytes;
        if (v.cam === "Cam_M4_Shelter") shGpu += v.bytes;
      }

      telemetry.cpuStaticBytesCurrent = cSt;
      telemetry.cpuDynamicBytesCurrent = cDyn;
      telemetry.cpuWetnessBytesCurrent = cWet;
      telemetry.cpuDecodedBytesCurrent = cSt + cDyn + cWet;
      if (telemetry.cpuDecodedBytesCurrent > telemetry.cpuDecodedBytesPeak) {
        telemetry.cpuDecodedBytesPeak = telemetry.cpuDecodedBytesCurrent;
      }
      telemetry.inFlightStagingBytesCurrent = stg;
      if (stg > telemetry.inFlightStagingBytesPeak) telemetry.inFlightStagingBytesPeak = stg;
      telemetry.packBufferBytesCurrent = pBuf;
      if (pBuf > telemetry.packBufferBytesPeak) telemetry.packBufferBytesPeak = pBuf;

      const simCpu = telemetry.cpuDecodedBytesCurrent + stg + pBuf;
      telemetry.simultaneousCpuMemoryBytesCurrent = simCpu;
      if (simCpu > telemetry.simultaneousCpuMemoryBytesPeak) telemetry.simultaneousCpuMemoryBytesPeak = simCpu;

      telemetry.gpuStaticBytesCurrent = gSt;
      telemetry.gpuDynamicBytesCurrent = gDyn;
      telemetry.gpuWetnessBytesCurrent = gWet;
      telemetry.gpuTextureBytesCurrent = gSt + gDyn + gWet;
      if (telemetry.gpuTextureBytesCurrent > telemetry.gpuTextureBytesPeak) {
        telemetry.gpuTextureBytesPeak = telemetry.gpuTextureBytesCurrent;
      }

      const simTot = simCpu + telemetry.gpuTextureBytesCurrent;
      telemetry.simultaneousTotalMemoryBytesCurrent = simTot;
      if (simTot > telemetry.simultaneousTotalMemoryBytesPeak) telemetry.simultaneousTotalMemoryBytesPeak = simTot;

      telemetry.shelterResidentCpuBytes = shCpu;
      telemetry.shelterResidentGpuBytes = shGpu;
      const shTot = shCpu + shGpu;
      if (shTot > telemetry.shelterResidentPeakBytes) telemetry.shelterResidentPeakBytes = shTot;
    }

    function closeAndCancelAsyncBitmaps(minEp, keepCam, minF, maxF, keepStaticCam) {
      for (const [k, ent] of asyncBitmapCache.entries()) {
        if (ent.frame === -1 && ((keepCam && ent.cam === keepCam) || (keepStaticCam && ent.cam === keepStaticCam))) continue;
        const outOfEp = typeof minEp === "number" && ent.epoch < minEp;
        const outOfWin = keepCam && (ent.cam !== keepCam || ent.frame < minF || ent.frame > maxF);
        if (outOfEp || outOfWin) {
          ent.cancelled = true;
          if (ent.bm) { try { ent.bm.close(); } catch (_) {} ent.bm = null; }
          asyncBitmapCache.delete(k);
          telemetry.cancelledJobsCount += 1;
        }
      }
      updateMemoryTelemetry();
    }

    // =========================================================================
    // PACK & NETWORK FETCHERS (M3PK v1 + 404 Fallback + On-Demand Shelter/Wet)
    // =========================================================================
    function evictOldPacks(keepPackId) {
      while (packBufferCache.size > MAX_PACK_BUFFERS) {
        let vk = null, vs = Infinity;
        for (const [pk, pv] of packBufferCache.entries()) {
          if (pk === keepPackId) continue;
          if (pv.lastUsedSeq < vs) { vs = pv.lastUsedSeq; vk = pk; }
        }
        if (!vk) break;
        const v = packBufferCache.get(vk);
        v.payload = null;
        packBufferCache.delete(vk);
        telemetry.packEvictionCount += 1;
      }
      updateMemoryTelemetry();
    }

    function parseM3Pack(buf) {
      const dv = new DataView(buf);
      if (dv.getUint8(0) !== 0x4d || dv.getUint8(1) !== 0x33 || dv.getUint8(2) !== 0x50 || dv.getUint8(3) !== 0x4b) {
        throw new Error("Invalid M3PK magic");
      }
      const hdrLen = dv.getUint32(4, true);
      const hdr = JSON.parse(new TextDecoder().decode(new Uint8Array(buf, 8, hdrLen)));
      const payload = new Uint8Array(buf, 8 + hdrLen);
      const entries = new Map();
      for (const e of hdr.entries) entries.set(e.rel, [e.offset, e.bytes]);
      return { payload, entries, totalBytes: buf.byteLength };
    }

    async function ensurePack(packId, isPrefetch, frameStats) {
      if (packBufferCache.has(packId)) {
        const hit = packBufferCache.get(packId);
        hit.lastUsedSeq = ++lruSeq;
        return hit;
      }
      if (inFlightPacks.has(packId)) {
        telemetry.inFlightPackCoalescedCount += 1;
        return inFlightPacks.get(packId);
      }
      const meta = PACK_IDX && PACK_IDX.packs && PACK_IDX.packs[packId];
      if (!meta) { failedPacks.add(packId); return null; }
      const p = (async () => {
        try {
          const t0 = performance.now();
          const resp = await fetch(bases.m3bPackBase + meta.file);
          if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
          const buf = await resp.arrayBuffer();
          const fetchMs = performance.now() - t0;
          const tu0 = performance.now();
          const parsed = parseM3Pack(buf);
          const unpackMs = performance.now() - tu0;
          const prevCnt = packFetchCounts.get(packId) || 0;
          packFetchCounts.set(packId, prevCnt + 1);
          seenPackIds.add(packId);
          telemetry.packFetchCount += 1;
          telemetry.packUniqueCount = seenPackIds.size;
          telemetry.networkRequestsTotal += 1;
          telemetry.networkBytesTotal += buf.byteLength;
          if (isPrefetch) { telemetry.networkRequestsPrefetch += 1; telemetry.networkBytesPrefetch += buf.byteLength; }
          else { telemetry.networkBytesForeground += buf.byteLength; }
          if (prevCnt > 0) { telemetry.packDuplicateFetchCount += 1; telemetry.packDuplicateBytes += buf.byteLength; }
          telemetry.packFetchLog.push({ packId, bytes: buf.byteLength, isDuplicate: prevCnt > 0, isPrefetch: !!isPrefetch });
          if (frameStats) { frameStats.packFetchMs += fetchMs; frameStats.packUnpackMs += unpackMs; }

          // Retain the 8 tiny compressed terminal slices in D+ mode (NOT Mode C!)
          if (state.scheduleMode !== "C" && packId.endsWith("_static_shared")) {
            for (const [relKey, [off, len]] of parsed.entries.entries()) {
              if (!relKey.includes("_static/")) sharedEndPoseSlices.set(relKey, parsed.payload.slice(off, off + len));
            }
          }
          parsed.lastUsedSeq = ++lruSeq;
          packBufferCache.set(packId, parsed);
          evictOldPacks(packId);
          updateMemoryTelemetry();
          return parsed;
        } catch (_) {
          failedPacks.add(packId);
          telemetry.packFallbackCount += 1;
          return null;
        } finally {
          inFlightPacks.delete(packId);
        }
      })();
      inFlightPacks.set(packId, p);
      return p;
    }

    async function fetchDirectUrlBlob(url, category, isPrefetch) {
      if (inFlightFetches.has(url)) return inFlightFetches.get(url);
      const p = (async () => {
        try {
          const resp = await fetch(url);
          if (!resp.ok) throw new Error(`HTTP ${resp.status}: ${url}`);
          const buf = await resp.arrayBuffer();
          telemetry.networkRequestsTotal += 1;
          telemetry.networkBytesTotal += buf.byteLength;
          if (isPrefetch) { telemetry.networkRequestsPrefetch += 1; telemetry.networkBytesPrefetch += buf.byteLength; }
          else { telemetry.networkBytesForeground += buf.byteLength; }
          if (category === "shelter") {
            telemetry.shelterNetworkRequests += 1;
            telemetry.shelterNetworkBytes += buf.byteLength;
          } else if (category === "wetness") {
            telemetry.wetnessNetworkRequests += 1;
            telemetry.wetnessNetworkBytes += buf.byteLength;
          }
          return { blob: new Blob([buf], { type: "image/png" }), bytes: buf.byteLength };
        } finally {
          inFlightFetches.delete(url);
        }
      })();
      inFlightFetches.set(url, p);
      return p;
    }

    async function fetchM3AssetBlob(rel, isPrefetch, frameStats) {
      if (state.scheduleMode !== "C" && sharedEndPoseSlices.has(rel)) {
        const sl = sharedEndPoseSlices.get(rel);
        return { blob: new Blob([sl], { type: "image/png" }), bytes: sl.byteLength };
      }
      const map = PACK_IDX && (PACK_IDX.rel_to_pack || PACK_IDX.relToPack);
      const packId = map ? map[rel] : null;
      if (packId && !failedPacks.has(packId)) {
        const pk = await ensurePack(packId, isPrefetch, frameStats);
        if (pk && pk.entries.has(rel)) {
          const [off, len] = pk.entries.get(rel);
          return { blob: new Blob([pk.payload.subarray(off, off + len)], { type: "image/png" }), bytes: len };
        }
      }
      return fetchDirectUrlBlob(bases.m3RuntimeBase + rel, "m3_loose", isPrefetch);
    }

    // Shallow native async createImageBitmap lookahead (shared by BOTH Canvas2D D+ and WebGL2 GL2!)
    function startBitmapLookahead(assetSpec, needStraightAlpha, camName, f, epoch) {
      const bk = assetSpec.key + "|" + (needStraightAlpha ? "1" : "0");
      if (asyncBitmapCache.has(bk)) return;
      const ent = { promise: null, bm: null, bytes: 0, cam: camName, frame: f, epoch, cancelled: false };
      ent.promise = (async () => {
        try {
          const { blob } = assetSpec.kind === "m3"
            ? await fetchM3AssetBlob(assetSpec.rel, true, null)
            : await fetchDirectUrlBlob(assetSpec.url, assetSpec.category, true);
          if (ent.cancelled || (f >= 0 && epoch < validStreamEpoch)) {
            asyncBitmapCache.delete(bk); updateMemoryTelemetry(); return null;
          }
          const bm = needStraightAlpha
            ? await createImageBitmap(blob, { premultiplyAlpha: "none", colorSpaceConversion: "none" })
            : await createImageBitmap(blob, { colorSpaceConversion: "none" });
          if (ent.cancelled || (f >= 0 && epoch < validStreamEpoch)) {
            bm.close(); asyncBitmapCache.delete(bk); updateMemoryTelemetry(); return null;
          }
          ent.bm = bm;
          ent.bytes = bm.width * bm.height * 4;
          updateMemoryTelemetry();
          return bm;
        } catch (_) {
          asyncBitmapCache.delete(bk); updateMemoryTelemetry(); return null;
        }
      })();
      asyncBitmapCache.set(bk, ent);
    }

    async function acquireBitmap(assetSpec, needStraightAlpha, isPrefetch, frameStats) {
      const bk = assetSpec.key + "|" + (needStraightAlpha ? "1" : "0");
      if (state.scheduleMode !== "C" && asyncBitmapCache.has(bk)) {
        const ent = asyncBitmapCache.get(bk);
        asyncBitmapCache.delete(bk);
        const bm = ent.bm || await ent.promise;
        ent.bm = null; ent.bytes = 0;
        updateMemoryTelemetry();
        if (bm) {
          if (frameStats) frameStats.lookaheadHit = true;
          return bm;
        }
      }
      const { blob } = assetSpec.kind === "m3"
        ? await fetchM3AssetBlob(assetSpec.rel, isPrefetch, frameStats)
        : await fetchDirectUrlBlob(assetSpec.url, assetSpec.category, isPrefetch);
      return needStraightAlpha
        ? await createImageBitmap(blob, { premultiplyAlpha: "none", colorSpaceConversion: "none" })
        : await createImageBitmap(blob, { colorSpaceConversion: "none" });
    }

    function extractPixelsFromBitmap(bm, needStraightAlpha) {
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
        if (c2dScratch.width < w) c2dScratch.width = w;
        if (c2dScratch.height < h) c2dScratch.height = h;
        c2dScratchCtx.clearRect(0, 0, w, h);
        c2dScratchCtx.drawImage(bm, 0, 0);
        data = new Uint8Array(c2dScratchCtx.getImageData(0, 0, w, h).data.buffer);
      }
      bm.close();
      return { w, h, data };
    }

    function uploadBitmapToGlTex(bm, frameStats) {
      const t0 = performance.now();
      const w = bm.width, h = bm.height;
      const tex = gl.createTexture();
      gl.bindTexture(gl.TEXTURE_2D, tex);
      gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, false);
      gl.pixelStorei(gl.UNPACK_COLORSPACE_CONVERSION_WEBGL, gl.NONE);
      gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, false);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.NEAREST);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.NEAREST);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA8, gl.RGBA, gl.UNSIGNED_BYTE, bm);
      bm.close();
      const dt = performance.now() - t0;
      telemetry.glUploadCount += 1;
      if (frameStats) frameStats.glUploadMs += dt;
      return { tex, w, h, bytes: w * h * 4 };
    }

    // Asset spec builders for M3 (Work/Lookback) and M4b (Shelter)
    function getM3FrameRefs(cam, f) {
      return IDX.frames[String(f)].assets[cam];
    }
    function getM3Rois(cam, f) {
      const fm = IDX.frames[String(f)];
      return cam === "Cam_E0_Work" ? fm.workRois : IDX.lookbackRois;
    }
    function getShelterFrameSpecs(f) {
      const cf = Math.min(f, LANDING_F);
      const b = bases.m4bRuntimeBase;
      const mk = (sub) => ({ kind: "direct", key: "m4b:" + sub, url: b + sub, category: "shelter" });
      return {
        water: mk(`water_b/water_b_f${pad3(f)}_rgba.png`),
        deck: mk(`deck_shadow_c/deck_shadow_f${pad3(f)}_rgba.png`),
        workerRgba: mk(`worker_c/worker_f${pad3(f)}_rgba.png`),
        workerRg16: mk(`worker_c/worker_f${pad3(f)}_rg16_id.png`),
        crateRgba: mk(`crate_c/crate_f${pad3(cf)}_rgba.png`),
        crateRg16: mk(`crate_c/crate_f${pad3(cf)}_rg16_id.png`),
      };
    }
    function getWetnessSpecsForCam(cam) {
      const wcfg = CFG.weathering.cameras[cam];
      const st = wcfg.stone_quay;
      const wd = wcfg.wood_jetty;
      const useSync = cam === "Cam_M1_Lookback" && state.m1SyncedMask && st.syncedFile;
      const stUrl = bases[useSync ? st.syncedBaseKey : st.baseKey] + (useSync ? st.syncedFile : st.file);
      const wdUrl = bases[wd.baseKey] + wd.file;
      return {
        stone: { kind: "direct", key: "wet:" + stUrl, url: stUrl, category: cam === "Cam_M4_Shelter" ? "shelter" : "wetness", roi: st.roi, isL8: false, constRgbU8: null },
        wood: { kind: "direct", key: "wet:" + wdUrl, url: wdUrl, category: cam === "Cam_M4_Shelter" ? "shelter" : "wetness", roi: wd.roi, isL8: wd.mode === "l8_const", constRgbU8: wd.constRgbU8 || null },
      };
    }

    // =========================================================================
    // CPU RESOURCE LOADERS (Canvas2D Backend)
    // =========================================================================
    async function ensureStaticCpu(cam, isPrefetch, frameStats) {
      if (staticCpuCache.has(cam)) return staticCpuCache.get(cam);
      const ik = "cpuSt:" + cam;
      if (inFlightDecodes.has(ik)) return inFlightDecodes.get(ik);
      const p = (async () => {
        if (cam === "Cam_M4_Shelter") {
          const bSt = bases.m4StaticBase;
          const bRt = bases.m4bRuntimeBase;
          const [plBm, zBm, shRgbaBm, shRg16Bm] = await Promise.all([
            acquireBitmap({ kind: "direct", key: "m4:plate", url: bSt + "m4_plate.png", category: "shelter" }, false, isPrefetch, frameStats),
            acquireBitmap({ kind: "direct", key: "m4:rg16", url: bSt + "static_rg16_id.png", category: "shelter" }, false, isPrefetch, frameStats),
            acquireBitmap({ kind: "direct", key: "m4b:shipRgba", url: bRt + "ship_f1_roi_rgba.png", category: "shelter" }, true, isPrefetch, frameStats),
            acquireBitmap({ kind: "direct", key: "m4b:shipRg16", url: bRt + "ship_f1_roi_rg16_id.png", category: "shelter" }, false, isPrefetch, frameStats),
          ]);
          const pl = extractPixelsFromBitmap(plBm, false);
          const zO = extractPixelsFromBitmap(zBm, false);
          const shR = extractPixelsFromBitmap(shRgbaBm, true);
          const shZ0 = extractPixelsFromBitmap(shRg16Bm, false);
          const n = IMG_W * IMG_H;
          const plateLin = new Float32Array(n * 3);
          for (let i = 0; i < n; i++) {
            plateLin[i * 3] = SRGB_TO_LIN[pl.data[i * 4]];
            plateLin[i * 3 + 1] = SRGB_TO_LIN[pl.data[i * 4 + 1]];
            plateLin[i * 3 + 2] = SRGB_TO_LIN[pl.data[i * 4 + 2]];
          }
          const statZ = decodeDepthArray(zO.data, zO.w, zO.h);
          const shipZ = fillAAFringeDepth(decodeDepthArray(shZ0.data, shZ0.w, shZ0.h), shR.data, shR.w, shR.h, true, 2);
          const shipObj = { w: shR.w, h: shR.h, rgba: shR.data, zFill: shipZ, roi: CFG.shelterRois.ship };
          const bytes = pl.data.byteLength + plateLin.byteLength + statZ.byteLength + shR.data.byteLength + shipZ.byteLength;
          const obj = { cam, cfg: { neighbor8: true }, plateU8: pl.data, plateLin, statZ, shipObj, wetKey: "dry", wetPlateU8: null, wetPlateLin: null, wetBytes: 0, bytes };
          staticCpuCache.set(cam, obj);
          updateMemoryTelemetry();
          return obj;
        }
        const cfg = IDX.staticInputs[cam];
        const mk = (rel) => ({ kind: "m3", key: "m3:" + rel, rel });
        const [plBm, zBm, dkBm, shBm, wtBm] = await Promise.all([
          acquireBitmap(mk(cfg.plate), false, isPrefetch, frameStats),
          acquireBitmap(mk(cfg.staticRg16), false, isPrefetch, frameStats),
          acquireBitmap(mk(cfg.receiverDeck), false, isPrefetch, frameStats),
          acquireBitmap(mk(cfg.staticShadowMask), false, isPrefetch, frameStats),
          acquireBitmap(mk(cfg.waterMask), false, isPrefetch, frameStats),
        ]);
        const pl = extractPixelsFromBitmap(plBm, false);
        const zO = extractPixelsFromBitmap(zBm, false);
        const dk = extractPixelsFromBitmap(dkBm, false);
        const sh = extractPixelsFromBitmap(shBm, false);
        const wt = extractPixelsFromBitmap(wtBm, false);
        const n = IMG_W * IMG_H;
        const plateLin = new Float32Array(n * 3);
        for (let i = 0; i < n; i++) {
          plateLin[i * 3] = SRGB_TO_LIN[pl.data[i * 4]];
          plateLin[i * 3 + 1] = SRGB_TO_LIN[pl.data[i * 4 + 1]];
          plateLin[i * 3 + 2] = SRGB_TO_LIN[pl.data[i * 4 + 2]];
        }
        const statZ = decodeDepthArray(zO.data, zO.w, zO.h);
        const deckAllowed = new Uint8Array(n);
        const waterAllowed = new Uint8Array(n);
        for (let i = 0; i < n; i++) {
          const k = i * 4;
          deckAllowed[i] = (dk.data[k] >= 128 && sh.data[k] < 128) ? 1 : 0;
          waterAllowed[i] = wt.data[k] >= 128 ? 1 : 0;
        }
        const bytes = pl.data.byteLength + plateLin.byteLength + statZ.byteLength + deckAllowed.byteLength + waterAllowed.byteLength;
        const obj = { cam, cfg, plateU8: pl.data, plateLin, statZ, deckAllowed, waterAllowed, wetKey: "dry", wetPlateU8: null, wetPlateLin: null, wetBytes: 0, bytes };
        staticCpuCache.set(cam, obj);
        updateMemoryTelemetry();
        return obj;
      })();
      inFlightDecodes.set(ik, p);
      try { return await p; } finally { inFlightDecodes.delete(ik); }
    }

    async function ensureWetnessMasksCpu(cam, isPrefetch, frameStats) {
      const specs = getWetnessSpecsForCam(cam);
      const loadOne = async (spec, surfaceName) => {
        if (wetnessCpuCache.has(spec.url)) return wetnessCpuCache.get(spec.url);
        const bm = await acquireBitmap(spec, !spec.isL8, isPrefetch, frameStats);
        const o = extractPixelsFromBitmap(bm, !spec.isL8);
        let data;
        if (spec.isL8) {
          const n = o.w * o.h;
          data = new Uint8Array(n);
          for (let i = 0; i < n; i++) data[i] = o.data[i * 4];
        } else {
          data = o.data;
        }
        const ent = { cam, surface: surfaceName, w: o.w, h: o.h, isL8: spec.isL8, constRgbU8: spec.constRgbU8, roi: spec.roi, data, bytes: data.byteLength };
        wetnessCpuCache.set(spec.url, ent);
        updateMemoryTelemetry();
        return ent;
      };
      const [stM, wdM] = await Promise.all([loadOne(specs.stone, "stone_quay"), loadOne(specs.wood, "wood_jetty")]);
      return { stone: stM, wood: wdM };
    }

    async function ensureWettedStaticPlateCpu(st, cam, frameStats) {
      const wk = weatherCacheKey(cam);
      if (wk === "dry") {
        return { plateU8: st.plateU8, plateLin: st.plateLin, wetKey: "dry" };
      }
      if (st.wetKey === wk && st.wetPlateU8 && st.wetPlateLin) {
        return { plateU8: st.wetPlateU8, plateLin: st.wetPlateLin, wetKey: wk };
      }
      const masks = await ensureWetnessMasksCpu(cam, false, frameStats);
      if (!st.wetPlateU8) {
        st.wetPlateU8 = new Uint8ClampedArray(st.plateU8.length);
        st.wetPlateLin = new Float32Array(st.plateLin.length);
        st.wetBytes = st.wetPlateU8.byteLength + st.wetPlateLin.byteLength;
      }
      st.wetPlateU8.set(st.plateU8);
      st.wetPlateLin.set(st.plateLin);
      const mats = CFG.weathering.materials;
      applySurfaceWetnessCpu(st.wetPlateU8, st.wetPlateLin, st.plateU8, masks.stone.roi, masks.stone.data, masks.stone.isL8, masks.stone.constRgbU8, mats.stone_quay, state.rainWetness, state.dryTimeMin);
      applySurfaceWetnessCpu(st.wetPlateU8, st.wetPlateLin, st.plateU8, masks.wood.roi, masks.wood.data, masks.wood.isL8, masks.wood.constRgbU8, mats.wood_jetty, state.rainWetness, state.dryTimeMin);
      st.wetKey = wk;
      updateMemoryTelemetry();
      return { plateU8: st.wetPlateU8, plateLin: st.wetPlateLin, wetKey: wk };
    }

    async function getDyn1ChCpu(spec, kind, cam, f, isPrefetch, frameStats) {
      if (dynCpuCache.has(spec.key)) { const h = dynCpuCache.get(spec.key); h.frames.add(f); h.lastUsedSeq = ++lruSeq; return h; }
      if (inFlightDecodes.has(spec.key)) return inFlightDecodes.get(spec.key);
      const p = (async () => {
        const bm = await acquireBitmap(spec, false, isPrefetch, frameStats);
        const o = extractPixelsFromBitmap(bm, false);
        const n = o.w * o.h;
        const a1 = new Uint8Array(n);
        for (let i = 0; i < n; i++) a1[i] = o.data[i * 4];
        const ent = { kind, cam, frames: new Set([f]), w: o.w, h: o.h, data: a1, bytes: a1.byteLength, lastUsedSeq: ++lruSeq, pinned: false };
        dynCpuCache.set(spec.key, ent);
        updateMemoryTelemetry();
        return ent;
      })();
      inFlightDecodes.set(spec.key, p);
      try { return await p; } finally { inFlightDecodes.delete(spec.key); }
    }

    async function getDynRgbaCpu(spec, kind, cam, f, isPrefetch, frameStats) {
      if (dynCpuCache.has(spec.key)) { const h = dynCpuCache.get(spec.key); h.frames.add(f); h.lastUsedSeq = ++lruSeq; return h; }
      if (inFlightDecodes.has(spec.key)) return inFlightDecodes.get(spec.key);
      const p = (async () => {
        const bm = await acquireBitmap(spec, true, isPrefetch, frameStats);
        const o = extractPixelsFromBitmap(bm, true);
        const ent = { kind, cam, frames: new Set([f]), w: o.w, h: o.h, data: o.data, bytes: o.data.byteLength, lastUsedSeq: ++lruSeq, pinned: false };
        dynCpuCache.set(spec.key, ent);
        updateMemoryTelemetry();
        return ent;
      })();
      inFlightDecodes.set(spec.key, p);
      try { return await p; } finally { inFlightDecodes.delete(spec.key); }
    }

    async function getDynActorCpu(rgbaSpec, rg16Spec, cam, f, n8, aaAlphaMin, isPrefetch, frameStats) {
      const ck = rgbaSpec.key + "|" + rg16Spec.key;
      if (dynCpuCache.has(ck)) { const h = dynCpuCache.get(ck); h.frames.add(f); h.lastUsedSeq = ++lruSeq; return h; }
      if (inFlightDecodes.has(ck)) return inFlightDecodes.get(ck);
      const p = (async () => {
        const [rBm, zBm] = await Promise.all([
          acquireBitmap(rgbaSpec, true, isPrefetch, frameStats),
          acquireBitmap(rg16Spec, false, isPrefetch, frameStats),
        ]);
        const ro = extractPixelsFromBitmap(rBm, true);
        const zo = extractPixelsFromBitmap(zBm, false);
        const zFill = fillAAFringeDepth(decodeDepthArray(zo.data, zo.w, zo.h), ro.data, ro.w, ro.h, n8, aaAlphaMin);
        const ent = { kind: "actor", cam, frames: new Set([f]), w: ro.w, h: ro.h, rgba: ro.data, zFill, bytes: ro.data.byteLength + zFill.byteLength, lastUsedSeq: ++lruSeq, pinned: false };
        dynCpuCache.set(ck, ent);
        updateMemoryTelemetry();
        return ent;
      })();
      inFlightDecodes.set(ck, p);
      try { return await p; } finally { inFlightDecodes.delete(ck); }
    }

    // =========================================================================
    // GPU RESOURCE LOADERS (WebGL2 Backend — ZERO readerGl.readPixels!)
    // =========================================================================
    async function ensureStaticGpu(cam, isPrefetch, frameStats) {
      if (staticGpuCache.has(cam)) return staticGpuCache.get(cam);
      const ik = "gpuSt:" + cam;
      if (inFlightDecodes.has(ik)) return inFlightDecodes.get(ik);
      const p = (async () => {
        if (cam === "Cam_M4_Shelter") {
          const bSt = bases.m4StaticBase;
          const bRt = bases.m4bRuntimeBase;
          const [plBm, zBm, shRgbaBm, shRg16Bm] = await Promise.all([
            acquireBitmap({ kind: "direct", key: "m4:plate", url: bSt + "m4_plate.png", category: "shelter" }, false, isPrefetch, frameStats),
            acquireBitmap({ kind: "direct", key: "m4:rg16", url: bSt + "static_rg16_id.png", category: "shelter" }, false, isPrefetch, frameStats),
            acquireBitmap({ kind: "direct", key: "m4b:shipRgba", url: bRt + "ship_f1_roi_rgba.png", category: "shelter" }, true, isPrefetch, frameStats),
            acquireBitmap({ kind: "direct", key: "m4b:shipRg16", url: bRt + "ship_f1_roi_rg16_id.png", category: "shelter" }, false, isPrefetch, frameStats),
          ]);
          const plate = uploadBitmapToGlTex(plBm, frameStats);
          const statRg16 = uploadBitmapToGlTex(zBm, frameStats);
          const shipRgba = uploadBitmapToGlTex(shRgbaBm, frameStats);
          const shipRg16 = uploadBitmapToGlTex(shRg16Bm, frameStats);
          const obj = { cam, cfg: { neighbor8: true }, plate, statRg16, shipRgba, shipRg16, bytes: plate.bytes + statRg16.bytes + shipRgba.bytes + shipRg16.bytes };
          staticGpuCache.set(cam, obj);
          updateMemoryTelemetry();
          return obj;
        }
        const cfg = IDX.staticInputs[cam];
        const mk = (rel) => ({ kind: "m3", key: "m3:" + rel, rel });
        const [plBm, zBm, dkBm, shBm, wtBm] = await Promise.all([
          acquireBitmap(mk(cfg.plate), false, isPrefetch, frameStats),
          acquireBitmap(mk(cfg.staticRg16), false, isPrefetch, frameStats),
          acquireBitmap(mk(cfg.receiverDeck), false, isPrefetch, frameStats),
          acquireBitmap(mk(cfg.staticShadowMask), false, isPrefetch, frameStats),
          acquireBitmap(mk(cfg.waterMask), false, isPrefetch, frameStats),
        ]);
        const plate = uploadBitmapToGlTex(plBm, frameStats);
        const statRg16 = uploadBitmapToGlTex(zBm, frameStats);
        const deckMask = uploadBitmapToGlTex(dkBm, frameStats);
        const shadowMask = uploadBitmapToGlTex(shBm, frameStats);
        const waterMask = uploadBitmapToGlTex(wtBm, frameStats);
        const obj = { cam, cfg, plate, statRg16, deckMask, shadowMask, waterMask, bytes: plate.bytes + statRg16.bytes + deckMask.bytes + shadowMask.bytes + waterMask.bytes };
        staticGpuCache.set(cam, obj);
        updateMemoryTelemetry();
        return obj;
      })();
      inFlightDecodes.set(ik, p);
      try { return await p; } finally { inFlightDecodes.delete(ik); }
    }

    async function ensureWetnessMasksGpu(cam, isPrefetch, frameStats) {
      const specs = getWetnessSpecsForCam(cam);
      const loadOne = async (spec, surfaceName) => {
        if (wetnessGpuCache.has(spec.url)) return wetnessGpuCache.get(spec.url);
        const bm = await acquireBitmap(spec, !spec.isL8, isPrefetch, frameStats);
        const t = uploadBitmapToGlTex(bm, frameStats);
        const ent = { cam, surface: surfaceName, roi: spec.roi, isL8: spec.isL8, constRgbU8: spec.constRgbU8, ...t };
        wetnessGpuCache.set(spec.url, ent);
        updateMemoryTelemetry();
        return ent;
      };
      const [stone, wood] = await Promise.all([loadOne(specs.stone, "stone_quay"), loadOne(specs.wood, "wood_jetty")]);
      return { stone, wood };
    }

    async function getDynGpuTex(spec, kind, cam, f, needStraightAlpha, isPrefetch, frameStats) {
      const gk = "gpu:" + spec.key;
      if (dynGpuCache.has(gk)) { const h = dynGpuCache.get(gk); h.frames.add(f); h.lastUsedSeq = ++lruSeq; return h; }
      if (inFlightDecodes.has(gk)) return inFlightDecodes.get(gk);
      const p = (async () => {
        const bm = await acquireBitmap(spec, needStraightAlpha, isPrefetch, frameStats);
        const t = uploadBitmapToGlTex(bm, frameStats);
        const ent = { kind, cam, frames: new Set([f]), ...t, lastUsedSeq: ++lruSeq, pinned: false };
        dynGpuCache.set(gk, ent);
        updateMemoryTelemetry();
        return ent;
      })();
      inFlightDecodes.set(gk, p);
      try { return await p; } finally { inFlightDecodes.delete(gk); }
    }

    // =========================================================================
    // BOUNDED EVICTION & EXPLICIT SHELTER RECLAMATION
    // =========================================================================
    function isEntryInWindow(entry) {
      const curF = state.worldFrame;
      const curCam = state.camera;
      const backWin = state.scheduleMode === "C" ? 3 : 2;
      const aheadWin = state.scheduleMode === "C" ? 5 : Math.max(2, lookaheadFrames);
      if (entry.cam !== curCam) return false;
      for (const f of entry.frames) {
        if (f >= curF - backWin && f <= curF + aheadWin) return true;
      }
      return false;
    }

    function evictCaches() {
      for (const [k, v] of dynCpuCache.entries()) {
        if (v.pinned || isEntryInWindow(v)) continue;
        telemetry.cpuEvictionCount += 1;
        telemetry.cpuEvictedBytesTotal += v.bytes;
        if (v.cam === "Cam_M4_Shelter") telemetry.shelterReclaimedBytesTotal += v.bytes;
        dynCpuCache.delete(k);
      }
      if (gl) {
        for (const [k, v] of dynGpuCache.entries()) {
          if (v.pinned || isEntryInWindow(v)) continue;
          gl.deleteTexture(v.tex);
          telemetry.gpuEvictionCount += 1;
          telemetry.gpuEvictedBytesTotal += v.bytes;
          if (v.cam === "Cam_M4_Shelter") telemetry.shelterReclaimedBytesTotal += v.bytes;
          dynGpuCache.delete(k);
        }
      }
      updateMemoryTelemetry();
    }

    function releaseShelterCache() {
      let reclaimed = 0;
      if (staticCpuCache.has("Cam_M4_Shelter")) {
        const v = staticCpuCache.get("Cam_M4_Shelter");
        reclaimed += v.bytes + (v.wetBytes || 0);
        staticCpuCache.delete("Cam_M4_Shelter");
      }
      for (const [k, v] of dynCpuCache.entries()) {
        if (v.cam === "Cam_M4_Shelter") { reclaimed += v.bytes; dynCpuCache.delete(k); telemetry.cpuEvictionCount += 1; telemetry.cpuEvictedBytesTotal += v.bytes; }
      }
      for (const [k, v] of wetnessCpuCache.entries()) {
        if (v.cam === "Cam_M4_Shelter") { reclaimed += v.bytes; wetnessCpuCache.delete(k); }
      }
      if (gl) {
        if (staticGpuCache.has("Cam_M4_Shelter")) {
          const v = staticGpuCache.get("Cam_M4_Shelter");
          gl.deleteTexture(v.plate.tex); gl.deleteTexture(v.statRg16.tex);
          gl.deleteTexture(v.shipRgba.tex); gl.deleteTexture(v.shipRg16.tex);
          reclaimed += v.bytes;
          staticGpuCache.delete("Cam_M4_Shelter");
        }
        for (const [k, v] of dynGpuCache.entries()) {
          if (v.cam === "Cam_M4_Shelter") { gl.deleteTexture(v.tex); reclaimed += v.bytes; dynGpuCache.delete(k); telemetry.gpuEvictionCount += 1; telemetry.gpuEvictedBytesTotal += v.bytes; }
        }
        for (const [k, v] of wetnessGpuCache.entries()) {
          if (v.cam === "Cam_M4_Shelter") { gl.deleteTexture(v.tex); reclaimed += v.bytes; wetnessGpuCache.delete(k); }
        }
      }
      for (const [k, ent] of asyncBitmapCache.entries()) {
        if (ent.cam === "Cam_M4_Shelter") {
          ent.cancelled = true;
          if (ent.bm) { try { ent.bm.close(); } catch (_) {} ent.bm = null; }
          asyncBitmapCache.delete(k);
        }
      }
      telemetry.shelterReclaimedBytesTotal += reclaimed;
      updateMemoryTelemetry();
      if (onHudUpdate) onHudUpdate();
      return reclaimed;
    }

    // =========================================================================
    // SHALLOW LOOKAHEAD SCHEDULER (Strict Zero-Download Shelter Guard!)
    // =========================================================================
    function scheduleShallowLookahead(curCam, curF, epoch, isSequential) {
      if (state.scheduleMode === "C" || !prefetchEnabledParam || !state.gateAllowed) return;
      const L = state.layers;
      const dir = state.lastDirection >= 0 ? 1 : -1;
      const minF = dir > 0 ? curF : (curF - lookaheadFrames);
      const maxF = dir > 0 ? (curF + lookaheadFrames) : curF;

      // Determine next cut camera ONLY along current active route (NEVER touch Shelter in B_tail_work!)
      let keepStaticCam = null;
      if (!state.manualCamera) {
        const nextCut = CFG.cuts[state.cutId];
        if (nextCut) {
          for (const seg of nextCut.segments) {
            if (seg.camera !== curCam && seg.start > curF && seg.start <= curF + 40) {
              if (seg.camera !== "Cam_M4_Shelter" || curF >= seg.start - 4) keepStaticCam = seg.camera;
              break;
            }
          }
        }
      }
      closeAndCancelAsyncBitmaps(epoch, curCam, minF, maxF, keepStaticCam);

      for (let d = 1; d <= lookaheadFrames; d++) {
        const tf = curF + dir * d;
        if (tf < F_MIN || tf > F_MAX) continue;
        const targetCam = state.manualCamera ? curCam : getCutCamera(state.cutId, tf);
        // Never prefetch Shelter if out of range or if curCam is not Shelter & route doesn't use Shelter
        if (targetCam === "Cam_M4_Shelter" && !isShelterAllowedAt(tf)) continue;
        if (targetCam === "Cam_M4_Shelter") {
          const sp = getShelterFrameSpecs(tf);
          const isGl = state.renderer === "webgl2";
          const hasK = (k) => isGl ? dynGpuCache.has("gpu:" + k) : dynCpuCache.has(k);
          if (L.water && L.ship && !hasK(sp.water.key)) startBitmapLookahead(sp.water, true, targetCam, tf, epoch);
          if (L.shadow && !hasK(sp.deck.key)) startBitmapLookahead(sp.deck, true, targetCam, tf, epoch);
          if (L.worker) {
            if (isGl) {
              if (!hasK(sp.workerRgba.key)) startBitmapLookahead(sp.workerRgba, true, targetCam, tf, epoch);
              if (!hasK(sp.workerRg16.key)) startBitmapLookahead(sp.workerRg16, false, targetCam, tf, epoch);
            } else if (!dynCpuCache.has(sp.workerRgba.key + "|" + sp.workerRg16.key)) {
              startBitmapLookahead(sp.workerRgba, true, targetCam, tf, epoch);
              startBitmapLookahead(sp.workerRg16, false, targetCam, tf, epoch);
            }
          }
          if (L.crate) {
            if (isGl) {
              if (!hasK(sp.crateRgba.key)) startBitmapLookahead(sp.crateRgba, true, targetCam, tf, epoch);
              if (!hasK(sp.crateRg16.key)) startBitmapLookahead(sp.crateRg16, false, targetCam, tf, epoch);
            } else if (!dynCpuCache.has(sp.crateRgba.key + "|" + sp.crateRg16.key)) {
              startBitmapLookahead(sp.crateRgba, true, targetCam, tf, epoch);
              startBitmapLookahead(sp.crateRg16, false, targetCam, tf, epoch);
            }
          }
          continue;
        }
        const refs = getM3FrameRefs(targetCam, tf);
        const mk = (rel) => ({ kind: "m3", key: "m3:" + rel, rel });
        const isGl = state.renderer === "webgl2";
        const hasM3 = (rel) => isGl ? dynGpuCache.has("gpu:m3:" + rel) : dynCpuCache.has("m3:" + rel);
        if (L.shadow && !hasM3(refs.deck_alpha)) startBitmapLookahead(mk(refs.deck_alpha), false, targetCam, tf, epoch);
        if (L.water && L.ship && !hasM3(refs.water_rgba)) startBitmapLookahead(mk(refs.water_rgba), true, targetCam, tf, epoch);
        if (L.ship) {
          if (isGl) {
            if (!hasM3(refs.ship_rgba)) startBitmapLookahead(mk(refs.ship_rgba), true, targetCam, tf, epoch);
            if (!hasM3(refs.ship_rg16)) startBitmapLookahead(mk(refs.ship_rg16), false, targetCam, tf, epoch);
          } else if (!dynCpuCache.has("m3:" + refs.ship_rgba + "|m3:" + refs.ship_rg16)) {
            startBitmapLookahead(mk(refs.ship_rgba), true, targetCam, tf, epoch);
            startBitmapLookahead(mk(refs.ship_rg16), false, targetCam, tf, epoch);
          }
        }
        if (L.worker) {
          if (isGl) {
            if (!hasM3(refs.worker_rgba)) startBitmapLookahead(mk(refs.worker_rgba), true, targetCam, tf, epoch);
            if (!hasM3(refs.worker_rg16)) startBitmapLookahead(mk(refs.worker_rg16), false, targetCam, tf, epoch);
          } else if (!dynCpuCache.has("m3:" + refs.worker_rgba + "|m3:" + refs.worker_rg16)) {
            startBitmapLookahead(mk(refs.worker_rgba), true, targetCam, tf, epoch);
            startBitmapLookahead(mk(refs.worker_rg16), false, targetCam, tf, epoch);
          }
        }
        if (L.crate) {
          if (isGl) {
            if (!hasM3(refs.crate_rgba)) startBitmapLookahead(mk(refs.crate_rgba), true, targetCam, tf, epoch);
            if (!hasM3(refs.crate_rg16)) startBitmapLookahead(mk(refs.crate_rg16), false, targetCam, tf, epoch);
          } else if (!dynCpuCache.has("m3:" + refs.crate_rgba + "|m3:" + refs.crate_rg16)) {
            startBitmapLookahead(mk(refs.crate_rgba), true, targetCam, tf, epoch);
            startBitmapLookahead(mk(refs.crate_rg16), false, targetCam, tf, epoch);
          }
        }
      }

      // Warm upcoming route camera static ONCE during sequential playback (strictly on-route!)
      if (isSequential && keepStaticCam && keepStaticCam !== "Cam_M4_Shelter") {
        const cached = state.renderer === "webgl2" ? staticGpuCache.has(keepStaticCam) : staticCpuCache.has(keepStaticCam);
        if (!cached) {
          const cfg = IDX.staticInputs[keepStaticCam];
          for (const sr of [cfg.plate, cfg.staticRg16, cfg.receiverDeck, cfg.staticShadowMask, cfg.waterMask]) {
            startBitmapLookahead({ kind: "m3", key: "m3:" + sr, rel: sr }, false, keepStaticCam, -1, epoch);
          }
        }
      }
    }

    // =========================================================================
    // CANVAS2D COMPOSITOR (Dirty-Rect Active-ROI Mode D+ & Full-Frame Mode C)
    // =========================================================================
    function compositeCanvas2D(cam, camLayerKey, st, plateU8, plateLin, rois, L, deckObj, waterObj, actList, useDirtyRect) {
      const outU8 = scratchImgData.data;
      const linBuf = scratchLinBuf;
      const fullRedraw = !useDirtyRect || (dirtyCanvasKey !== camLayerKey) || !L.bg;

      if (fullRedraw) {
        if (L.bg) { linBuf.set(plateLin); outU8.set(plateU8); }
        else { linBuf.fill(0); outU8.fill(0); }
      } else {
        const px0 = prevDirtyRect[0], py0 = prevDirtyRect[1], px1 = prevDirtyRect[2], py1 = prevDirtyRect[3];
        if (px1 > px0 && py1 > py0) {
          const cnt3 = (px1 - px0) * 3, cnt4 = (px1 - px0) * 4;
          for (let y = py0; y < py1; y++) {
            const rowPx = y * IMG_W + px0;
            const o3 = rowPx * 3, o4 = rowPx * 4;
            linBuf.set(plateLin.subarray(o3, o3 + cnt3), o3);
            outU8.set(plateU8.subarray(o4, o4 + cnt4), o4);
          }
        }
      }

      const toU8 = cam === "Cam_M4_Shelter" ? linToU8Exact : linToU8Lut4095;
      let cx0 = IMG_W, cy0 = IMG_H, cx1 = 0, cy1 = 0;
      const expandDirty = (r) => {
        if (r[0] < cx0) cx0 = r[0];
        if (r[1] < cy0) cy0 = r[1];
        if (r[0] + r[2] > cx1) cx1 = r[0] + r[2];
        if (r[1] + r[3] > cy1) cy1 = r[1] + r[3];
      };

      if (cam === "Cam_M4_Shelter") {
        // Exact M4b Tier C order: plate+wet -> water_b -> deck_shadow_c -> actors
        if (L.water && L.ship && waterObj) {
          const [wx0, wy0, wrw, wrh] = rois.water;
          expandDirty(rois.water);
          const wData = waterObj.data, ww = waterObj.w;
          for (let y = 0; y < wrh; y++) {
            const gyRow = (wy0 + y) * IMG_W + wx0, wRow = y * ww;
            for (let x = 0; x < wrw; x++) {
              const s4 = (wRow + x) * 4;
              const rawA = wData[s4 + 3];
              if (rawA === 0) continue;
              const a = rawA / 255, omA = 1 - a;
              const gi = gyRow + x, p3 = gi * 3, o4 = gi * 4;
              const nr = linBuf[p3] * omA + SRGB_TO_LIN[wData[s4]] * a;
              const ng = linBuf[p3 + 1] * omA + SRGB_TO_LIN[wData[s4 + 1]] * a;
              const nb = linBuf[p3 + 2] * omA + SRGB_TO_LIN[wData[s4 + 2]] * a;
              linBuf[p3] = nr; linBuf[p3 + 1] = ng; linBuf[p3 + 2] = nb;
              outU8[o4] = toU8(nr); outU8[o4 + 1] = toU8(ng); outU8[o4 + 2] = toU8(nb); outU8[o4 + 3] = 255;
            }
          }
        }
        if (L.shadow && deckObj) {
          const [dx0, dy0, drw, drh] = rois.deck;
          expandDirty(rois.deck);
          const dData = deckObj.data, dw = deckObj.w;
          for (let y = 0; y < drh; y++) {
            const gyRow = (dy0 + y) * IMG_W + dx0, dRow = y * dw;
            for (let x = 0; x < drw; x++) {
              const s4 = (dRow + x) * 4;
              const rawA = dData[s4 + 3];
              if (rawA === 0) continue;
              const a = rawA / 255, omA = 1 - a;
              const gi = gyRow + x, p3 = gi * 3, o4 = gi * 4;
              const nr = linBuf[p3] * omA + SRGB_TO_LIN[dData[s4]] * a;
              const ng = linBuf[p3 + 1] * omA + SRGB_TO_LIN[dData[s4 + 1]] * a;
              const nb = linBuf[p3 + 2] * omA + SRGB_TO_LIN[dData[s4 + 2]] * a;
              linBuf[p3] = nr; linBuf[p3 + 1] = ng; linBuf[p3 + 2] = nb;
              outU8[o4] = toU8(nr); outU8[o4 + 1] = toU8(ng); outU8[o4 + 2] = toU8(nb); outU8[o4 + 3] = 255;
            }
          }
        }
      } else {
        // Exact M3 Work & Lookback order: plate+wet -> T3 deck shadow -> water_V2 -> actors
        if (L.shadow && deckObj) {
          const [dx0, dy0, drw, drh] = rois.deck;
          expandDirty(rois.deck);
          const dData = deckObj.data, dw = deckObj.w, dAllow = st.deckAllowed;
          const isTint = st.cfg.deckMode === "m1_tint";
          const tint = st.cfg.deckTintLin || [0.30, 0.36, 0.42];
          const floor = st.cfg.shadowFloorLin || [0.022, 0.017, 0.012];
          const t0 = tint[0], t1 = tint[1], t2 = tint[2];
          const f0 = floor[0], f1 = floor[1], f2 = floor[2];
          for (let y = 0; y < drh; y++) {
            const gyRow = (dy0 + y) * IMG_W + dx0, dRow = y * dw;
            for (let x = 0; x < drw; x++) {
              const gi = gyRow + x;
              if (!dAllow[gi]) continue;
              const rawA = dData[dRow + x];
              if (rawA === 0) continue;
              const a = rawA / 255, omA = 1 - a;
              const p3 = gi * 3, o4 = gi * 4;
              const r = linBuf[p3], g = linBuf[p3 + 1], b = linBuf[p3 + 2];
              const nr = isTint ? (r * omA + r * t0 * a) : (r * omA + f0 * a);
              const ng = isTint ? (g * omA + g * t1 * a) : (g * omA + f1 * a);
              const nb = isTint ? (b * omA + b * t2 * a) : (b * omA + f2 * a);
              linBuf[p3] = nr; linBuf[p3 + 1] = ng; linBuf[p3 + 2] = nb;
              outU8[o4] = toU8(nr); outU8[o4 + 1] = toU8(ng); outU8[o4 + 2] = toU8(nb); outU8[o4 + 3] = 255;
            }
          }
        }
        if (L.water && L.ship && waterObj) {
          const [wx0, wy0, wrw, wrh] = rois.water;
          expandDirty(rois.water);
          const wData = waterObj.data, ww = waterObj.w, wAllow = st.waterAllowed;
          for (let y = 0; y < wrh; y++) {
            const gyRow = (wy0 + y) * IMG_W + wx0, wRow = y * ww;
            for (let x = 0; x < wrw; x++) {
              const gi = gyRow + x;
              if (!wAllow[gi]) continue;
              const s4 = (wRow + x) * 4;
              const rawA = wData[s4 + 3];
              if (rawA === 0) continue;
              const a = rawA / 255, omA = 1 - a;
              const p3 = gi * 3, o4 = gi * 4;
              const nr = linBuf[p3] * omA + SRGB_TO_LIN[wData[s4]] * a;
              const ng = linBuf[p3 + 1] * omA + SRGB_TO_LIN[wData[s4 + 1]] * a;
              const nb = linBuf[p3 + 2] * omA + SRGB_TO_LIN[wData[s4 + 2]] * a;
              linBuf[p3] = nr; linBuf[p3 + 1] = ng; linBuf[p3 + 2] = nb;
              outU8[o4] = toU8(nr); outU8[o4 + 1] = toU8(ng); outU8[o4 + 2] = toU8(nb); outU8[o4 + 3] = 255;
            }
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
              const si = ry * A.w + rx, s4 = si * 4;
              const al = A.rgba[s4 + 3];
              if (al === 0) continue;
              const az = A.z[si];
              if (az <= szTol) {
                const key = az + A.prio * TIE_BREAK_M;
                const af = al / 255;
                const rf = SRGB_TO_LIN[A.rgba[s4]], gf = SRGB_TO_LIN[A.rgba[s4 + 1]], bf = SRGB_TO_LIN[A.rgba[s4 + 2]];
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
              if (k1 < k0) { let t; t=k0;k0=k1;k1=t; t=a0;a0=a1;a1=t; t=r0;r0=r1;r1=t; t=g0;g0=g1;g1=t; t=b0;b0=b1;b1=t; }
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
            outU8[o4] = toU8(fgR + trans * linBuf[p3]);
            outU8[o4 + 1] = toU8(fgG + trans * linBuf[p3 + 1]);
            outU8[o4 + 2] = toU8(fgB + trans * linBuf[p3 + 2]);
            outU8[o4 + 3] = 255;
          }
        }
      }

      cx0 = Math.max(0, cx0); cy0 = Math.max(0, cy0); cx1 = Math.min(IMG_W, cx1); cy1 = Math.min(IMG_H, cy1);
      const bx0 = fullRedraw ? 0 : Math.min(prevDirtyRect[0], cx0);
      const by0 = fullRedraw ? 0 : Math.min(prevDirtyRect[1], cy0);
      const bx1 = fullRedraw ? IMG_W : Math.max(prevDirtyRect[2], cx1);
      const by1 = fullRedraw ? IMG_H : Math.max(prevDirtyRect[3], cy1);
      dirtyCanvasKey = useDirtyRect ? camLayerKey : null;
      prevDirtyRect = [cx0, cy0, cx1, cy1];

      const tPut0 = performance.now();
      if (bx1 > bx0 && by1 > by0) {
        ctx2d.putImageData(scratchImgData, 0, 0, bx0, by0, bx1 - bx0, by1 - by0);
      }
      return performance.now() - tPut0;
    }

    // =========================================================================
    // WEBGL2 DRAW + EXPLICIT COMPLETION FENCE (Honest GPU/SwiftShader Timing!)
    // =========================================================================
    function drawWebGL2Frame(cam, stG, wetG, rois, L, dynTexs) {
      const tDraw0 = performance.now();
      gl.viewport(0, 0, IMG_W, IMG_H);
      gl.useProgram(glProg);
      gl.bindVertexArray(glVao);

      const bindU = (unit, loc, tex) => {
        gl.activeTexture(gl.TEXTURE0 + unit);
        gl.bindTexture(gl.TEXTURE_2D, tex || dummyTex);
        gl.uniform1i(loc, unit);
      };
      const isSh = cam === "Cam_M4_Shelter";
      const isLb = cam === "Cam_M1_Lookback";
      bindU(0, glLocs.uPlate, stG.plate.tex);
      bindU(1, glLocs.uStaticRg16, stG.statRg16.tex);
      bindU(2, glLocs.uDeckMask, isSh ? dummyTex : stG.deckMask.tex);
      bindU(3, glLocs.uShadowMask, isSh ? dummyTex : stG.shadowMask.tex);
      bindU(4, glLocs.uWaterMask, isSh ? dummyTex : stG.waterMask.tex);
      bindU(5, glLocs.uDeckAlpha, dynTexs.deck ? dynTexs.deck.tex : dummyTex);
      bindU(6, glLocs.uWaterRgba, dynTexs.water ? dynTexs.water.tex : dummyTex);
      bindU(7, glLocs.uShipRgba, dynTexs.shipRgba ? dynTexs.shipRgba.tex : dummyTex);
      bindU(8, glLocs.uShipRg16, dynTexs.shipRg16 ? dynTexs.shipRg16.tex : dummyTex);
      bindU(9, glLocs.uWorkerRgba, dynTexs.workerRgba ? dynTexs.workerRgba.tex : dummyTex);
      bindU(10, glLocs.uWorkerRg16, dynTexs.workerRg16 ? dynTexs.workerRg16.tex : dummyTex);
      bindU(11, glLocs.uCrateRgba, dynTexs.crateRgba ? dynTexs.crateRgba.tex : dummyTex);
      bindU(12, glLocs.uCrateRg16, dynTexs.crateRg16 ? dynTexs.crateRg16.tex : dummyTex);
      bindU(13, glLocs.uWetStone, wetG ? wetG.stone.tex : dummyTex);
      bindU(14, glLocs.uWetWood, wetG ? wetG.wood.tex : dummyTex);

      gl.uniform2i(glLocs.uRes, IMG_W, IMG_H);
      gl.uniform4iv(glLocs.uDeckRoi, rois.deck);
      gl.uniform4iv(glLocs.uWaterRoi, rois.water);
      gl.uniform4iv(glLocs.uShipRoi, rois.ship);
      gl.uniform4iv(glLocs.uWorkerRoi, rois.worker);
      gl.uniform4iv(glLocs.uCrateRoi, rois.crate);
      gl.uniform4iv(glLocs.uWetStoneRoi, wetG ? wetG.stone.roi : [0, 0, 0, 0]);
      gl.uniform4iv(glLocs.uWetWoodRoi, wetG ? wetG.wood.roi : [0, 0, 0, 0]);

      gl.uniform1i(glLocs.uCamKind, isSh ? 2 : (isLb ? 1 : 0));
      gl.uniform1i(glLocs.uEnableBg, L.bg ? 1 : 0);
      gl.uniform1i(glLocs.uEnableWet, (wetG && isWetActive()) ? 1 : 0);
      gl.uniform1i(glLocs.uEnableDeck, (L.shadow && dynTexs.deck) ? 1 : 0);
      gl.uniform1i(glLocs.uEnableWater, (L.water && L.ship && dynTexs.water) ? 1 : 0);
      gl.uniform1i(glLocs.uEnableShip, (L.ship && dynTexs.shipRgba && dynTexs.shipRg16) ? 1 : 0);
      gl.uniform1i(glLocs.uEnableWorker, (L.worker && dynTexs.workerRgba && dynTexs.workerRg16) ? 1 : 0);
      gl.uniform1i(glLocs.uEnableCrate, (L.crate && dynTexs.crateRgba && dynTexs.crateRg16) ? 1 : 0);

      gl.uniform1i(glLocs.uDeckMode, (!isSh && stG.cfg.deckMode === "m1_tint") ? 1 : 0);
      gl.uniform1i(glLocs.uNeighbor8, (isSh || stG.cfg.neighbor8) ? 1 : 0);
      gl.uniform1f(glLocs.uAaAlphaMin, isSh ? (2.5 / 255.0) : 0.0);
      const tint = (!isSh && stG.cfg.deckTintLin) ? stG.cfg.deckTintLin : [0.30, 0.36, 0.42];
      const flr = (!isSh && stG.cfg.shadowFloorLin) ? stG.cfg.shadowFloorLin : [0.022, 0.017, 0.012];
      gl.uniform3f(glLocs.uDeckTint, tint[0], tint[1], tint[2]);
      gl.uniform3f(glLocs.uShadowFloor, flr[0], flr[1], flr[2]);

      const useConstWood = !!(wetG && wetG.wood.isL8 && wetG.wood.constRgbU8);
      gl.uniform1i(glLocs.uWoodUseConstRgb, useConstWood ? 1 : 0);
      const wc = useConstWood ? wetG.wood.constRgbU8 : [0, 255, 255];
      gl.uniform3f(glLocs.uWoodConstRgb, wc[0] / 255, wc[1] / 255, wc[2] / 255);

      gl.uniform1f(glLocs.uRainWetness, state.rainWetness);
      gl.uniform1f(glLocs.uDryTimeMin, state.dryTimeMin);
      const ms = CFG.weathering.materials.stone_quay;
      const mw = CFG.weathering.materials.wood_jetty;
      gl.uniform4f(glLocs.uStoneP0, ms.capacity_base, ms.capacity_retain_scale, ms.front_width, ms.evap_rate);
      gl.uniform4f(glLocs.uStoneP1, ms.wet_darken_max, ms.puddle_extra_darken, ms.sat_boost, ms.capillary_rim_darken);
      gl.uniform4f(glLocs.uStoneP2, ms.cool_sky_tint[0], ms.cool_sky_tint[1], ms.cool_sky_tint[2], ms.shadow_floor_guard);
      gl.uniform4f(glLocs.uWoodP0, mw.capacity_base, mw.capacity_retain_scale, mw.front_width, mw.evap_rate);
      gl.uniform4f(glLocs.uWoodP1, mw.wet_darken_max, mw.puddle_extra_darken, mw.sat_boost, mw.capillary_rim_darken);
      gl.uniform4f(glLocs.uWoodP2, mw.cool_sky_tint[0], mw.cool_sky_tint[1], mw.cool_sky_tint[2], mw.shadow_floor_guard);

      // Dirty-rect scissor for steady frames (preserveDrawingBuffer: true keeps unchanged wetted static plate intact)
      const glCamLayerKey = `${cam}|${weatherCacheKey(cam)}|${L.bg?1:0}${L.wetness?1:0}${L.shadow?1:0}${L.water?1:0}${L.ship?1:0}${L.worker?1:0}${L.crate?1:0}`;
      const enDeck = !!(L.shadow && dynTexs.deck);
      const enWater = !!(L.water && L.ship && dynTexs.water);
      const enShip = !!(L.ship && dynTexs.shipRgba && dynTexs.shipRg16);
      const enWorker = !!(L.worker && dynTexs.workerRgba && dynTexs.workerRg16);
      const enCrate = !!(L.crate && dynTexs.crateRgba && dynTexs.crateRg16);

      let cx0 = IMG_W, cy0 = IMG_H, cx1 = 0, cy1 = 0;
      const expandRect = (r) => {
        if (r && r[2] > 0 && r[3] > 0) {
          if (r[0] < cx0) cx0 = r[0];
          if (r[1] < cy0) cy0 = r[1];
          if (r[0] + r[2] > cx1) cx1 = r[0] + r[2];
          if (r[1] + r[3] > cy1) cy1 = r[1] + r[3];
        }
      };
      if (enDeck) expandRect(rois.deck);
      if (enWater) expandRect(rois.water);
      if (enShip) expandRect(rois.ship);
      if (enWorker) expandRect(rois.worker);
      if (enCrate) expandRect(rois.crate);
      cx0 = Math.max(0, Math.min(IMG_W, cx0));
      cy0 = Math.max(0, Math.min(IMG_H, cy0));
      cx1 = Math.max(0, Math.min(IMG_W, cx1));
      cy1 = Math.max(0, Math.min(IMG_H, cy1));

      const fullRedraw = (glDirtyKey !== glCamLayerKey) || !L.bg;
      let fenceX = 0, fenceY = 0;
      if (fullRedraw) {
        gl.disable(gl.SCISSOR_TEST);
        gl.drawArrays(gl.TRIANGLES, 0, 3);
      } else {
        const bx0 = Math.max(0, Math.min(prevGlDirtyRect[0], cx0));
        const by0 = Math.max(0, Math.min(prevGlDirtyRect[1], cy0));
        const bx1 = Math.min(IMG_W, Math.max(prevGlDirtyRect[2], cx1));
        const by1 = Math.min(IMG_H, Math.max(prevGlDirtyRect[3], cy1));
        if (bx1 > bx0 && by1 > by0) {
          const sy = IMG_H - by1;
          gl.enable(gl.SCISSOR_TEST);
          gl.scissor(bx0, sy, bx1 - bx0, by1 - by0);
          gl.drawArrays(gl.TRIANGLES, 0, 3);
          gl.disable(gl.SCISSOR_TEST);
          fenceX = bx0;
          fenceY = sy;
        }
      }
      glDirtyKey = glCamLayerKey;
      prevGlDirtyRect = [cx0, cy0, cx1, cy1];
      const tDrawEnd = performance.now();

      // Explicit completion fence inside the active drawn region: force GPU/SwiftShader rasterizer to finish!
      gl.readPixels(fenceX, fenceY, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, fencePx);
      const tFenceEnd = performance.now();
      return {
        drawSubmitMs: tDrawEnd - tDraw0,
        fenceMs: tFenceEnd - tDrawEnd,
      };
    }

    // =========================================================================
    // MAIN UNIFIED RENDER ENTRY
    // =========================================================================
    function syncVisibleCanvas() {
      canvas2d.style.display = state.renderer === "canvas2d" ? "block" : "none";
      canvasGl.style.display = state.renderer === "webgl2" ? "block" : "none";
    }

    function evaluateShipmentEvent(f, isForwardStep) {
      if (!state.gateAllowed) return;
      if (isForwardStep && f >= LANDING_F && state.shipmentArmed) {
        state.shipmentCount += 1;
        state.shipmentArmed = false;
      }
    }

    async function renderFrame(streamContinue) {
      const t0 = performance.now();
      syncVisibleCanvas();

      // Strict Shelter range guard BEFORE any fetch or render!
      if (state.camera === "Cam_M4_Shelter" && !isShelterAllowedAt(state.worldFrame)) {
        telemetry.shelterBlockedOutOfRangeCount += 1;
        state.camera = getCutCamera(state.cutId, state.worldFrame);
        if (state.camera === "Cam_M4_Shelter") state.camera = "Cam_E0_Work";
        state.manualCamera = false;
        dirtyCanvasKey = null;
        clearBothCanvases();
        releaseShelterCache();
      }

      const targetCam = state.camera;
      const targetFrame = state.worldFrame;
      const myRenderEpoch = ++navEpoch;
      const camChanged = state.lastCommittedCamera !== null && targetCam !== state.lastCommittedCamera;
      if (!streamContinue || camChanged) {
        validStreamEpoch = myRenderEpoch;
        closeAndCancelAsyncBitmaps(myRenderEpoch, null, 0, 0, targetCam);
      }

      if (!state.gateAllowed) {
        validStreamEpoch = myRenderEpoch + 1;
        closeAndCancelAsyncBitmaps(myRenderEpoch + 1, null, 0, 0, null);
        dirtyCanvasKey = null;
        clearBothCanvases();
        blockedBanner.style.display = "flex";
        blockedMeta.textContent = `sample=${state.buildState} | verdict=${state.gateVerdict} | simDispatch=0 | prefetch=0`;
        state.lastRenderMs = Number((performance.now() - t0).toFixed(2));
        if (onHudUpdate) onHudUpdate();
        return false;
      }
      blockedBanner.style.display = "none";

      const L = state.layers;
      const isSh = targetCam === "Cam_M4_Shelter";
      const useGl = state.renderer === "webgl2" && webgl2Available;
      const frameStats = { packFetchMs: 0, packUnpackMs: 0, glUploadMs: 0, lookaheadHit: false };

      if (state.scheduleMode !== "C") {
        scheduleShallowLookahead(targetCam, targetFrame, validStreamEpoch, streamContinue && !camChanged);
      }

      if (useGl) {
        // WEBGL2 SHADER PATH
        const pSt = ensureStaticGpu(targetCam, false, frameStats);
        const pWet = isWetActive() ? ensureWetnessMasksGpu(targetCam, false, frameStats) : Promise.resolve(null);
        let pDeck = Promise.resolve(null), pWater = Promise.resolve(null);
        let pShipR = Promise.resolve(null), pShipZ = Promise.resolve(null);
        let pWkR = Promise.resolve(null), pWkZ = Promise.resolve(null);
        let pCrR = Promise.resolve(null), pCrZ = Promise.resolve(null);
        let rois;

        if (isSh) {
          const sp = getShelterFrameSpecs(targetFrame);
          rois = { deck: CFG.shelterRois.dyn, water: CFG.shelterRois.water, ship: CFG.shelterRois.ship, worker: CFG.shelterRois.dyn, crate: CFG.shelterRois.dyn };
          if (L.shadow) pDeck = getDynGpuTex(sp.deck, "deck", targetCam, targetFrame, true, false, frameStats);
          if (L.water && L.ship) pWater = getDynGpuTex(sp.water, "water", targetCam, targetFrame, true, false, frameStats);
          if (L.worker) {
            pWkR = getDynGpuTex(sp.workerRgba, "actor", targetCam, targetFrame, true, false, frameStats);
            pWkZ = getDynGpuTex(sp.workerRg16, "actor", targetCam, targetFrame, false, false, frameStats);
          }
          if (L.crate) {
            pCrR = getDynGpuTex(sp.crateRgba, "actor", targetCam, targetFrame, true, false, frameStats);
            pCrZ = getDynGpuTex(sp.crateRg16, "actor", targetCam, targetFrame, false, false, frameStats);
          }
        } else {
          const refs = getM3FrameRefs(targetCam, targetFrame);
          rois = getM3Rois(targetCam, targetFrame);
          const mk = (rel) => ({ kind: "m3", key: "m3:" + rel, rel });
          if (L.shadow) pDeck = getDynGpuTex(mk(refs.deck_alpha), "deck", targetCam, targetFrame, false, false, frameStats);
          if (L.water && L.ship) pWater = getDynGpuTex(mk(refs.water_rgba), "water", targetCam, targetFrame, true, false, frameStats);
          if (L.ship) {
            pShipR = getDynGpuTex(mk(refs.ship_rgba), "actor", targetCam, targetFrame, true, false, frameStats);
            pShipZ = getDynGpuTex(mk(refs.ship_rg16), "actor", targetCam, targetFrame, false, false, frameStats);
          }
          if (L.worker) {
            pWkR = getDynGpuTex(mk(refs.worker_rgba), "actor", targetCam, targetFrame, true, false, frameStats);
            pWkZ = getDynGpuTex(mk(refs.worker_rg16), "actor", targetCam, targetFrame, false, false, frameStats);
          }
          if (L.crate) {
            pCrR = getDynGpuTex(mk(refs.crate_rgba), "actor", targetCam, targetFrame, true, false, frameStats);
            pCrZ = getDynGpuTex(mk(refs.crate_rg16), "actor", targetCam, targetFrame, false, false, frameStats);
          }
        }

        const [stG, wetG, dT, wT, shRT, shZT, wkRT, wkZT, crRT, crZT] = await Promise.all([
          pSt, pWet, pDeck, pWater, pShipR, pShipZ, pWkR, pWkZ, pCrR, pCrZ,
        ]);
        if (injectedDelayRule && injectedDelayRule.cam === targetCam && injectedDelayRule.frame === targetFrame && injectedDelayRule.delayMs > 0) {
          await new Promise((r) => setTimeout(r, injectedDelayRule.delayMs));
        }
        if (myRenderEpoch !== navEpoch || targetCam !== state.camera || targetFrame !== state.worldFrame) {
          telemetry.staleDiscardedCount += 1;
          return false;
        }
        const tAfterDec = performance.now();
        const dynTexs = {
          deck: dT, water: wT,
          shipRgba: isSh ? stG.shipRgba : shRT,
          shipRg16: isSh ? stG.shipRg16 : shZT,
          workerRgba: wkRT, workerRg16: wkZT,
          crateRgba: crRT, crateRg16: crZT,
        };
        const glTim = drawWebGL2Frame(targetCam, stG, wetG, rois, L, dynTexs);
        const tEnd = performance.now();

        if (frameStats.lookaheadHit) telemetry.lookaheadHits += 1; else telemetry.foregroundMisses += 1;
        state.lastCommittedCamera = targetCam;
        state.lastCommittedFrame = targetFrame;
        state.lastRenderMs = Number((tEnd - t0).toFixed(2));
        const decodeOnlyMs = Math.max(0, (tAfterDec - t0) - frameStats.glUploadMs);
        telemetry.lastPhaseMs = {
          packFetchMs: Number(frameStats.packFetchMs.toFixed(2)),
          packUnpackMs: Number(frameStats.packUnpackMs.toFixed(3)),
          decodeReadyMs: Number(decodeOnlyMs.toFixed(2)),
          compositeMs: Number((glTim.drawSubmitMs + glTim.fenceMs).toFixed(2)),
          putImageMs: 0,
          glUploadMs: Number(frameStats.glUploadMs.toFixed(2)),
          glDrawSubmitMs: Number(glTim.drawSubmitMs.toFixed(2)),
          glFenceMs: Number(glTim.fenceMs.toFixed(2)),
          totalCommitMs: Number((tEnd - t0).toFixed(2)),
          fromLookaheadHit: !!frameStats.lookaheadHit,
        };
      } else {
        // CANVAS2D DIRTY-RECT D+ (or MODE C) PATH
        const pSt = ensureStaticCpu(targetCam, false, frameStats);
        let pDeck = Promise.resolve(null), pWater = Promise.resolve(null);
        let pShip = Promise.resolve(null), pWorker = Promise.resolve(null), pCrate = Promise.resolve(null);
        let rois;

        if (isSh) {
          const sp = getShelterFrameSpecs(targetFrame);
          rois = { deck: CFG.shelterRois.dyn, water: CFG.shelterRois.water, ship: CFG.shelterRois.ship, worker: CFG.shelterRois.dyn, crate: CFG.shelterRois.dyn };
          if (L.shadow) pDeck = getDynRgbaCpu(sp.deck, "deck", targetCam, targetFrame, false, frameStats);
          if (L.water && L.ship) pWater = getDynRgbaCpu(sp.water, "water", targetCam, targetFrame, false, frameStats);
          if (L.worker) pWorker = getDynActorCpu(sp.workerRgba, sp.workerRg16, targetCam, targetFrame, true, 2, false, frameStats);
          if (L.crate) pCrate = getDynActorCpu(sp.crateRgba, sp.crateRg16, targetCam, targetFrame, true, 2, false, frameStats);
        } else {
          const refs = getM3FrameRefs(targetCam, targetFrame);
          rois = getM3Rois(targetCam, targetFrame);
          const n8 = !!IDX.staticInputs[targetCam].neighbor8;
          const mk = (rel) => ({ kind: "m3", key: "m3:" + rel, rel });
          if (L.shadow) pDeck = getDyn1ChCpu(mk(refs.deck_alpha), "deck", targetCam, targetFrame, false, frameStats);
          if (L.water && L.ship) pWater = getDynRgbaCpu(mk(refs.water_rgba), "water", targetCam, targetFrame, false, frameStats);
          if (L.ship) pShip = getDynActorCpu(mk(refs.ship_rgba), mk(refs.ship_rg16), targetCam, targetFrame, n8, 0, false, frameStats);
          if (L.worker) pWorker = getDynActorCpu(mk(refs.worker_rgba), mk(refs.worker_rg16), targetCam, targetFrame, n8, 0, false, frameStats);
          if (L.crate) pCrate = getDynActorCpu(mk(refs.crate_rgba), mk(refs.crate_rg16), targetCam, targetFrame, n8, 0, false, frameStats);
        }

        const [st, dObj, wObj, shObj, wkObj, crObj] = await Promise.all([pSt, pDeck, pWater, pShip, pWorker, pCrate]);
        const wetPlate = await ensureWettedStaticPlateCpu(st, targetCam, frameStats);
        if (injectedDelayRule && injectedDelayRule.cam === targetCam && injectedDelayRule.frame === targetFrame && injectedDelayRule.delayMs > 0) {
          await new Promise((r) => setTimeout(r, injectedDelayRule.delayMs));
        }
        if (myRenderEpoch !== navEpoch || targetCam !== state.camera || targetFrame !== state.worldFrame) {
          telemetry.staleDiscardedCount += 1;
          return false;
        }
        const tComp0 = performance.now();
        const actList = [];
        const shipUse = isSh ? (L.ship ? st.shipObj : null) : shObj;
        if (shipUse) actList.push({ rgba: shipUse.rgba, w: shipUse.w, z: shipUse.zFill, roi: rois.ship, prio: 2 });
        if (wkObj) actList.push({ rgba: wkObj.rgba, w: wkObj.w, z: wkObj.zFill, roi: rois.worker, prio: 1 });
        if (crObj) actList.push({ rgba: crObj.rgba, w: crObj.w, z: crObj.zFill, roi: rois.crate, prio: 0 });

        const camLayerKey = `${targetCam}:${wetPlate.wetKey}:${L.bg?1:0}${L.shadow?1:0}${L.water?1:0}${L.ship?1:0}${L.worker?1:0}${L.crate?1:0}`;
        const putMs = compositeCanvas2D(targetCam, camLayerKey, st, wetPlate.plateU8, wetPlate.plateLin, rois, L, dObj, wObj, actList, state.scheduleMode !== "C");
        const tCompEnd = performance.now();

        if (frameStats.lookaheadHit) telemetry.lookaheadHits += 1; else telemetry.foregroundMisses += 1;
        state.lastCommittedCamera = targetCam;
        state.lastCommittedFrame = targetFrame;
        state.lastRenderMs = Number((tCompEnd - t0).toFixed(2));
        telemetry.lastPhaseMs = {
          packFetchMs: Number(frameStats.packFetchMs.toFixed(2)),
          packUnpackMs: Number(frameStats.packUnpackMs.toFixed(3)),
          decodeReadyMs: Number((tComp0 - t0).toFixed(2)),
          compositeMs: Number((tCompEnd - tComp0).toFixed(2)),
          putImageMs: Number(putMs.toFixed(2)),
          glUploadMs: 0, glDrawSubmitMs: 0, glFenceMs: 0,
          totalCommitMs: Number((tCompEnd - t0).toFixed(2)),
          fromLookaheadHit: !!frameStats.lookaheadHit,
        };
      }

      evictCaches();
      if (onHudUpdate) onHudUpdate();
      return true;
    }

    // =========================================================================
    // PLAYBACK & CONTROLS
    // =========================================================================
    let playStartTs = 0, playStartFrame = F_MIN, lastPlayFrame = F_MIN, playPending = false;
    function rafPlayTick(ts) {
      if (!state.playing) return;
      if (!playStartTs) { playStartTs = ts; playStartFrame = state.worldFrame; lastPlayFrame = state.worldFrame; }
      const expectedF = Math.min(F_MAX, playStartFrame + Math.floor(((ts - playStartTs) * CFG.fps) / 1000));
      if (expectedF > lastPlayFrame && !playPending) {
        const isSeq = expectedF <= lastPlayFrame + Math.max(2, lookaheadFrames);
        lastPlayFrame = expectedF;
        state.lastDirection = 1;
        state.worldFrame = expectedF;
        if (!state.manualCamera) state.camera = getCutCamera(state.cutId, expectedF);
        evaluateShipmentEvent(expectedF, true);
        playPending = true;
        renderFrame(isSeq).then(() => {
          playPending = false;
          if (state.worldFrame >= F_MAX) { state.playing = false; if (onHudUpdate) onHudUpdate(); }
        });
      } else if (expectedF >= F_MAX && !playPending) {
        state.playing = false; if (onHudUpdate) onHudUpdate(); return;
      }
      requestAnimationFrame(rafPlayTick);
    }

    function startPlay() {
      if (!state.gateAllowed || state.playing) return;
      if (state.worldFrame < F_MIN || state.worldFrame >= F_MAX) {
        state.worldFrame = F_MIN;
        if (!state.manualCamera) state.camera = getCutCamera(state.cutId, F_MIN);
      }
      state.playing = true; playStartTs = 0; playPending = false;
      if (onHudUpdate) onHudUpdate();
      requestAnimationFrame(rafPlayTick);
    }

    function stopPlay() {
      state.playing = false;
      const ep = ++navEpoch;
      validStreamEpoch = ep;
      closeAndCancelAsyncBitmaps(ep, null, 0, 0, null);
      if (onHudUpdate) onHudUpdate();
    }

    async function clearAllCaches() {
      navEpoch++;
      validStreamEpoch = navEpoch;
      closeAndCancelAsyncBitmaps(navEpoch + 1, null, 0, 0, null);
      packBufferCache.clear(); inFlightPacks.clear(); failedPacks.clear();
      inFlightFetches.clear(); inFlightDecodes.clear(); sharedEndPoseSlices.clear();
      staticCpuCache.clear(); dynCpuCache.clear(); wetnessCpuCache.clear();
      if (gl) {
        for (const v of staticGpuCache.values()) {
          gl.deleteTexture(v.plate.tex); gl.deleteTexture(v.statRg16.tex);
          if (v.deckMask) gl.deleteTexture(v.deckMask.tex);
          if (v.shadowMask) gl.deleteTexture(v.shadowMask.tex);
          if (v.waterMask) gl.deleteTexture(v.waterMask.tex);
          if (v.shipRgba) gl.deleteTexture(v.shipRgba.tex);
          if (v.shipRg16) gl.deleteTexture(v.shipRg16.tex);
        }
        for (const v of dynGpuCache.values()) gl.deleteTexture(v.tex);
        for (const v of wetnessGpuCache.values()) gl.deleteTexture(v.tex);
      }
      staticGpuCache.clear(); dynGpuCache.clear(); wetnessGpuCache.clear();
      dirtyCanvasKey = null;
      glDirtyKey = null;
      seenPackIds.clear(); packFetchCounts.clear();
      telemetry.packFetchLog.length = 0;
      updateMemoryTelemetry();
    }

    async function setWorldFrame(f, optsStep) {
      const target = Math.max(F_MIN, Math.min(F_MAX, Number(f)));
      const prevF = state.worldFrame;
      const isForward = target > prevF;
      const isSeq = (optsStep && typeof optsStep.streamContinue === "boolean") ? optsStep.streamContinue : (target === prevF + 1);
      if (target !== prevF) state.lastDirection = isForward ? 1 : -1;
      state.worldFrame = target;
      if (!state.manualCamera && !(optsStep && optsStep.keepCamera)) {
        state.camera = getCutCamera(state.cutId, target);
      }
      evaluateShipmentEvent(target, isForward);
      return await renderFrame(isSeq);
    }

    async function setCamera(cam, isManual = true) {
      if (cam !== "Cam_E0_Work" && cam !== "Cam_M1_Lookback" && cam !== "Cam_M4_Shelter") {
        throw new Error("Invalid camera: " + cam);
      }
      if (cam === "Cam_M4_Shelter" && !isShelterAllowedAt(state.worldFrame)) {
        telemetry.shelterBlockedOutOfRangeCount += 1;
        state.camera = getCutCamera(state.cutId, state.worldFrame);
        if (state.camera === "Cam_M4_Shelter") state.camera = "Cam_E0_Work";
        state.manualCamera = false;
        dirtyCanvasKey = null;
        if (onHudUpdate) onHudUpdate();
        return false;
      }
      const prevCam = state.camera;
      const t0 = performance.now();
      state.manualCamera = isManual;
      state.camera = cam;
      const ok = await renderFrame(false);
      if (prevCam === "Cam_M4_Shelter" && cam !== "Cam_M4_Shelter") {
        // Evict shelter dynamic textures/buffers promptly when returning to dual-camera
        evictCaches();
      }
      if (ok) {
        state.lastSwitchMs = Number((performance.now() - t0).toFixed(2));
        if (onHudUpdate) onHudUpdate();
      }
      return ok;
    }

    async function setCut(cutId) {
      if (!CFG.cuts[cutId]) throw new Error("Invalid cutId: " + cutId);
      state.playing = false;
      const prevCut = state.cutId;
      state.cutId = cutId;
      state.manualCamera = false;
      state.camera = getCutCamera(cutId, state.worldFrame);
      if (prevCut === "Cut_B2" && cutId !== "Cut_B2") releaseShelterCache();
      await renderFrame(false);
    }

    async function setRenderer(rend) {
      const next = (rend === "webgl2" && webgl2Available) ? "webgl2" : "canvas2d";
      if (next === state.renderer) return true;
      state.playing = false;
      state.renderer = next;
      state.rendererPolicy = next;
      dirtyCanvasKey = null;
      await renderFrame(false);
      return true;
    }

    async function setScheduleMode(mode) {
      const next = String(mode).toUpperCase() === "C" ? "C" : "D+";
      if (next === state.scheduleMode) return;
      state.playing = false;
      await clearAllCaches();
      state.scheduleMode = next;
      await renderFrame(false);
    }

    async function setWeatherPreset(presetId) {
      const p = presetMap.get(presetId);
      if (!p) throw new Error("Unknown weather preset: " + presetId);
      state.weatherPreset = p.id;
      state.wetEnabled = !!p.enabled;
      state.rainWetness = Number(p.rain_wetness);
      state.dryTimeMin = Number(p.dry_time_min);
      dirtyCanvasKey = null;
      await renderFrame(false);
    }

    async function setDryTimeMin(minVal) {
      state.weatherPreset = "custom";
      state.wetEnabled = true;
      state.rainWetness = 1.0;
      state.dryTimeMin = Math.max(0, Math.min(90, Number(minVal)));
      dirtyCanvasKey = null;
      await renderFrame(false);
    }

    async function setM1SyncedMask(flag) {
      state.m1SyncedMask = !!flag;
      dirtyCanvasKey = null;
      await renderFrame(false);
    }

    async function setSample(sampleId) {
      state.playing = false;
      const g = evalSampleGate(true, sampleId);
      state.buildState = g.sampleId;
      state.gateAllowed = g.allowed;
      state.gateVerdict = g.verdict;
      state.gateReason = g.reason;
      state.simDispatch = 0;
      dirtyCanvasKey = null;
      await renderFrame(false);
    }

    async function replayFromStart() {
      state.playing = false;
      state.shipmentCount = 0;
      state.shipmentArmed = true;
      state.lastDirection = 1;
      state.worldFrame = F_MIN;
      if (!state.manualCamera) state.camera = getCutCamera(state.cutId, F_MIN);
      await renderFrame(false);
    }

    function getActiveCanvasDataURL() {
      return state.renderer === "webgl2" ? canvasGl.toDataURL("image/png") : canvas2d.toDataURL("image/png");
    }

    function getActiveCanvasPixels() {
      if (state.renderer === "webgl2" && gl) {
        const tmp = new Uint8Array(IMG_W * IMG_H * 4);
        gl.readPixels(0, 0, IMG_W, IMG_H, gl.RGBA, gl.UNSIGNED_BYTE, tmp);
        // Flip Y vertically to match Canvas2D top-down orientation
        const out = new Uint8ClampedArray(IMG_W * IMG_H * 4);
        const rowB = IMG_W * 4;
        for (let y = 0; y < IMG_H; y++) {
          out.set(tmp.subarray((IMG_H - 1 - y) * rowB, (IMG_H - y) * rowB), y * rowB);
        }
        return out;
      }
      return ctx2d.getImageData(0, 0, IMG_W, IMG_H).data;
    }

    // Built-in lightweight real-device GPU benchmark & JSON export (B_tail_work Sunny + S3 28m, D+ vs GL2)
    async function runSelfBenchmark(onProgress) {
      const pctOf = (arr, q) => {
        if (!arr.length) return 0;
        const s = arr.slice().sort((a, b) => a - b);
        return Number(s[Math.min(s.length - 1, Math.floor(s.length * q))].toFixed(2));
      };
      const origState = {
        cutId: state.cutId, manualCamera: state.manualCamera, camera: state.camera,
        renderer: state.renderer, scheduleMode: state.scheduleMode,
        weatherPreset: state.weatherPreset, wetEnabled: state.wetEnabled,
        rainWetness: state.rainWetness, dryTimeMin: state.dryTimeMin, worldFrame: state.worldFrame,
        lastDirection: state.lastDirection, shipmentCount: state.shipmentCount, shipmentArmed: state.shipmentArmed,
      };
      const resetPeakWatermarks = () => {
        telemetry.cpuDecodedBytesPeak = 0;
        telemetry.inFlightStagingBytesPeak = 0;
        telemetry.packBufferBytesPeak = 0;
        telemetry.simultaneousCpuMemoryBytesPeak = 0;
        telemetry.gpuTextureBytesPeak = 0;
        telemetry.simultaneousTotalMemoryBytesPeak = 0;
        telemetry.shelterResidentPeakBytes = 0;
      };
      const resetTimelineStart = () => {
        state.worldFrame = F_MIN;
        state.lastDirection = 1;
        state.camera = getCutCamera("B_tail_work", F_MIN);
        state.lastCommittedCamera = null;
        state.lastCommittedFrame = null;
        state.shipmentCount = 0;
        state.shipmentArmed = true;
      };
      const cases = [
        { renderer: "canvas2d", weather: "S0_off" },
        { renderer: "canvas2d", weather: "S3_partial_damp" },
      ];
      if (webgl2Available) {
        cases.push({ renderer: "webgl2", weather: "S0_off" });
        cases.push({ renderer: "webgl2", weather: "S3_partial_damp" });
      }
      const results = [];
      for (let idx = 0; idx < cases.length; idx++) {
        const c = cases[idx];
        if (onProgress) onProgress(`运行 ${idx + 1}/${cases.length}: ${c.renderer} · ${c.weather}...`);
        await clearAllCaches();
        resetPeakWatermarks();
        state.cutId = "B_tail_work"; state.manualCamera = false;
        state.scheduleMode = "D+"; state.renderer = c.renderer;
        const pr = presetMap.get(c.weather);
        state.weatherPreset = pr.id; state.wetEnabled = pr.enabled;
        state.rainWetness = pr.rain_wetness; state.dryTimeMin = pr.dry_time_min;
        resetTimelineStart();

        // Suite A: forced 102f
        const commits = [], decs = [], comps = [], ups = [], draws = [], fences = [];
        const t0A = performance.now();
        for (let f = F_MIN; f <= F_MAX; f++) {
          const cam = getCutCamera("B_tail_work", f);
          const cut = state.camera !== cam;
          state.camera = cam;
          const tf0 = performance.now();
          await setWorldFrame(f, { streamContinue: !cut && f > F_MIN });
          const dt = performance.now() - tf0;
          const ph = telemetry.lastPhaseMs;
          if (f > F_MIN) {
            commits.push(dt); decs.push(ph.decodeReadyMs); comps.push(ph.compositeMs);
            ups.push(ph.glUploadMs); draws.push(ph.glDrawSubmitMs); fences.push(ph.glFenceMs);
          }
        }
        const wallA = Number((performance.now() - t0A).toFixed(2));
        const suiteAMem = {
          cpuSimPeak: Number((telemetry.simultaneousCpuMemoryBytesPeak / 1048576).toFixed(2)),
          gpuTexPeak: Number((telemetry.gpuTextureBytesPeak / 1048576).toFixed(2)),
          totalSimPeak: Number((telemetry.simultaneousTotalMemoryBytesPeak / 1048576).toFixed(2)),
        };

        // Reset app cache & timeline before Suite B so real-time measurement starts cleanly from forward f060
        await clearAllCaches();
        resetPeakWatermarks();
        resetTimelineStart();

        // Suite B: real-time 4.25s
        const SLOT = 1000 / CFG.fps;
        const t0B = performance.now();
        let onTime = 0, late = 0, skipped = 0, rendered = 0, maxStall = 0, lastTs = t0B, cut096 = null, last161 = null;
        let f = F_MIN;
        while (f <= F_MAX) {
          const cam = getCutCamera("B_tail_work", f);
          const cut = state.camera !== cam;
          state.camera = cam;
          const deadline = t0B + (f - F_MIN + 1) * SLOT;
          const tf0 = performance.now();
          await setWorldFrame(f, { streamContinue: !cut && f > F_MIN });
          const tc = performance.now();
          if (rendered > 0 && tc - lastTs > maxStall) maxStall = tc - lastTs;
          lastTs = tc; rendered += 1;
          if (tc <= deadline) onTime += 1; else late += 1;
          if (cut && f >= 96 && cut096 === null) cut096 = Number((tc - tf0).toFixed(2));
          if (f === F_MAX) { last161 = Number((tc - tf0).toFixed(2)); break; }
          const nextSlot = F_MIN + Math.floor((tc - t0B) / SLOT);
          if (nextSlot > f + 1) {
            let tgt = Math.min(F_MAX, nextSlot);
            if (f < 96 && tgt > 96) tgt = 96;
            else if (f < 136 && tgt > 136) tgt = 136;
            skipped += Math.max(0, tgt - (f + 1));
            f = tgt;
          } else if (nextSlot <= f) {
            const w = ((f + 1 - F_MIN) * SLOT) - (tc - t0B);
            if (w > 1) await new Promise((r) => setTimeout(r, w));
            f += 1;
          } else { f += 1; }
        }
        results.push({
          renderer: c.renderer,
          weather: c.weather,
          suiteA_forced_102f: {
            wallMs: wallA,
            effectiveFps: Number((102000 / Math.max(1, wallA)).toFixed(2)),
            steadyCommitP50Ms: pctOf(commits, 0.5),
            steadyCommitP95Ms: pctOf(commits, 0.95),
            decodeP50Ms: pctOf(decs, 0.5),
            compositeP50Ms: pctOf(comps, 0.5),
            glUploadP50Ms: pctOf(ups, 0.5),
            glDrawSubmitP50Ms: pctOf(draws, 0.5),
            glFenceP50Ms: pctOf(fences, 0.5),
          },
          suiteB_realtime_4250ms: {
            onTimePresented: onTime, latePresented: late, totalRendered: rendered,
            skippedFrames: skipped, repeatedSlots: skipped,
            maxStallMs: Number(maxStall.toFixed(2)), cutF096Ms: cut096, lastF161Ms: last161,
          },
          memoryMiB: suiteAMem,
        });
      }
      // Restore prior UI state cleanly
      await clearAllCaches();
      resetPeakWatermarks();
      Object.assign(state, origState);
      state.lastCommittedCamera = null;
      state.lastCommittedFrame = null;
      dirtyCanvasKey = null;
      glDirtyKey = null;
      await renderFrame(false);
      return {
        schema: "starfire.m5b.device_self_benchmark.v1",
        generatedAtUtc: new Date().toISOString(),
        device: {
          userAgent: navigator.userAgent,
          hardwareConcurrency: navigator.hardwareConcurrency || null,
          devicePixelRatio: window.devicePixelRatio || 1,
          webgl2: { ...glInfo },
        },
        cut: "B_tail_work",
        results,
      };
    }

    return {
      CFG,
      IDX,
      glInfo,
      state,
      telemetry,
      isShelterAllowedAt,
      isWetActive,
      getCutCamera,
      setWorldFrame,
      setCamera,
      setCut,
      setRenderer,
      setScheduleMode,
      setWeatherPreset,
      setDryTimeMin,
      setM1SyncedMask,
      setSample,
      setLayers: async (patch) => { Object.assign(state.layers, patch); dirtyCanvasKey = null; await renderFrame(false); },
      setPureMode: (on) => { state.pureMode = !!on; document.body.classList.toggle("pure-mode", state.pureMode); },
      setInjectedDecodeDelay: (cam, frame, delayMs) => {
        injectedDelayRule = delayMs > 0 ? { cam, frame: Number(frame), delayMs: Number(delayMs) } : null;
      },
      startPlay,
      stopPlay,
      replayFromStart,
      releaseShelterCache,
      clearAllCaches,
      runSelfBenchmark,
      getActiveCanvasPixels,
      getActiveCanvasDataURL,
      getState: () => ({
        cutId: state.cutId,
        manualCamera: state.manualCamera,
        camera: state.camera,
        scheduleMode: state.scheduleMode,
        rendererPolicy: state.rendererPolicy,
        renderer: state.renderer,
        buildState: state.buildState,
        gateAllowed: state.gateAllowed,
        gateVerdict: state.gateVerdict,
        gateReason: state.gateReason,
        worldFrame: state.worldFrame,
        shelterAllowed: isShelterAllowedAt(state.worldFrame),
        lastCommittedCamera: state.lastCommittedCamera,
        lastCommittedFrame: state.lastCommittedFrame,
        playing: state.playing,
        shipmentCount: state.shipmentCount,
        shipmentArmed: state.shipmentArmed,
        simDispatch: state.simDispatch,
        weatherPreset: state.weatherPreset,
        wetEnabled: state.wetEnabled,
        rainWetness: state.rainWetness,
        dryTimeMin: state.dryTimeMin,
        m1SyncedMask: state.m1SyncedMask,
        coldLoadMs: state.coldLoadMs,
        lastRenderMs: state.lastRenderMs,
        lastSwitchMs: state.lastSwitchMs,
        ready: state.ready,
        glInfo: { ...glInfo },
        telemetry: { ...telemetry, lastPhaseMs: { ...telemetry.lastPhaseMs }, packFetchLogCount: telemetry.packFetchLog.length },
      }),
      boot: async () => {
        const tBoot = performance.now();
        evaluateShipmentEvent(state.worldFrame, false);
        await renderFrame(false);
        state.coldLoadMs = Number((performance.now() - tBoot).toFixed(2));
        state.ready = true;
        if (onHudUpdate) onHudUpdate();
      },
    };
  };
})();
