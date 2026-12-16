/*
 * Starfire M7 — Dual-Ecosystem Unified Real-Time Playback Engine & E8-L4 Close-Up Hot-Mount
 * (M6b 4-Camera Land Harbor + Zero M3 Pack Refetch + E8-L4 Close-Up LOD & Single-RGBA8 W5 Bronze B + Zero-Copy G1 Deep-Sea Ocean Harbor)
 *
 * Unifies:
 *   - Goal 1 (Zero M3 Duplicate Refetch): MAX_PACK_BUFFERS = 4 + undecoded static-pack guard eliminates
 *     M6b's occasional 1 M3 pack re-fetch (packDuplicateFetchCount === 0, wire ~23.71 MiB, saving 1.97 MiB).
 *   - Goal 2 (E8-L4 Close-Up LOD + Single-RGBA8 W5 Bronze B inside Cam_L4_Warehouse):
 *     Zero-copy hot-switch Tier A (M6-L4) <-> Tier B (E8-L4 LOD), 3.33% bronze static plate, single RGBA8
 *     W5 mask (R=dust/soot, G=damp/oil, B=bronze oxidation, A=writable interior) with B ON/OFF + maintenance
 *     0..0.75 polish recovery, 0 LSB non-metal honesty, max(G-R) <= 24/255, WebGL2 Pass 3 = 7/16 samplers,
 *     and full releaseL4Cache() -> 0 B reclamation on leave.
 *   - Goal 3 (G1 Deep-Sea Ocean Harbor Dual-Ecosystem Hot-Switch):
 *     Zero-copy mount of exp_ocean_g1 (1.66 MiB static + 1.431 MiB 60f dynamic = ~3.09 MiB) on the exact
 *     same RG16+ID + Rec.709 linear core (C2D ImageDecoder 0 readPixels & WebGL2 Pass 4 = 5/16 samplers).
 *     Strict dual-ecosystem network isolation (0 B G1 on Land; 0 B Land on ?eco=ocean cold boot), full
 *     releaseEcosystemCache() -> 0 B non-active CPU/VRAM reclamation while preserving Land clocks/events,
 *     f008 ID=52 coral arch 2,157 px occlusion, f038 single-fire oceanPodDockedCount=1 (simDispatch=0),
 *     full 60f pure-aquatic warm_pct=0.0000% & magenta_px=0, and E2 state gates enforced under ?eco=ocean.
 *   - Windows D3D11 Safe 5-Pass WebGL2 (MAX_TEXTURE_IMAGE_UNITS <= 16 Hard Redline):
 *     Pass 0: 3 | Pass 1: 6 | Pass 2: 14 | Pass 3 (L4+E8): 7 | Pass 4 (G1 Ocean): 5 -> max = 14 <= 16!
 */
(function () {
  "use strict";

  const IMG_W = 1344;
  const IMG_H = 756;
  const DEPTH_STEP_M = 0.003;
  const ZTOL = 0.008;
  const TIE_BREAK_M = 0.0001;
  const MAX_PACK_BUFFERS = 4;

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

  // Deterministic piecewise world-frame (f060..f161) -> E7 Role 2 frame (0..59)
  // Strictly aligned to E7 locked co-presence poses: f111->8, f136->25, f161->54 (0 px 2D overlap across all 102f!)
  function worldToRole2Frame(f) {
    if (f <= 111) return ((f - 103) % 60 + 60) % 60;
    if (f <= 136) return 8 + Math.round(((f - 111) * 17) / 25);
    return 25 + Math.round(((f - 136) * 29) / 25);
  }

  const IS_LITTLE_ENDIAN = new Uint8Array(new Uint32Array([1]).buffer)[0] === 1;

  function decodeDepthArray(rg16U8, w, h, isBgr) {
    const n = w * h;
    const out = new Float32Array(n);
    if (isBgr) {
      for (let i = 0; i < n; i++) {
        const k = i << 2;
        const code = (rg16U8[k + 2] << 8) | rg16U8[k + 1];
        out[i] = code > 0 ? code * DEPTH_STEP_M : Infinity;
      }
    } else {
      for (let i = 0; i < n; i++) {
        const k = i << 2;
        const code = (rg16U8[k] << 8) | rg16U8[k + 1];
        out[i] = code > 0 ? code * DEPTH_STEP_M : Infinity;
      }
    }
    return out;
  }

  function fillAAFringeDepth(zIn, rgbaData, w, h, neighbor8, alphaMinExclusive) {
    const z = new Float32Array(zIn);
    const aMin = alphaMinExclusive || 0;
    const n = w * h;
    let fringe = [];
    for (let i = 0; i < n; i++) {
      if (z[i] === Infinity && rgbaData[(i << 2) + 3] > aMin) fringe.push(i);
    }
    for (let pass = 0; pass < 2 && fringe.length > 0; pass++) {
      const m = fringe.length;
      const vals = new Float32Array(m);
      let changed = false;
      const nextFringe = pass === 0 ? [] : null;
      for (let k = 0; k < m; k++) {
        const i = fringe[k];
        const y = (i / w) | 0;
        const x = i - y * w;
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
        vals[k] = best;
        if (best < 1e30) changed = true;
        else if (nextFringe) nextFringe.push(i);
      }
      if (!changed) break;
      for (let k = 0; k < m; k++) {
        if (vals[k] < 1e30) z[fringe[k]] = vals[k];
      }
      fringe = nextFringe || [];
    }
    return z;
  }

  // Fused single-allocation RG16 depth decode + sparse 2-pass AA fringe fill (0 LSB bit-exact!)
  function decodeAndFillActorDepth(rg16U8, isBgr, rgbaData, w, h, neighbor8, alphaMinExclusive) {
    const n = w * h;
    const z = new Float32Array(n);
    const aMin = alphaMinExclusive || 0;
    let fringe = [];
    if (isBgr) {
      for (let i = 0; i < n; i++) {
        const k = i << 2;
        const code = (rg16U8[k + 2] << 8) | rg16U8[k + 1];
        if (code > 0) {
          z[i] = code * DEPTH_STEP_M;
        } else {
          z[i] = Infinity;
          if (rgbaData[k + 3] > aMin) fringe.push(i);
        }
      }
    } else {
      for (let i = 0; i < n; i++) {
        const k = i << 2;
        const code = (rg16U8[k] << 8) | rg16U8[k + 1];
        if (code > 0) {
          z[i] = code * DEPTH_STEP_M;
        } else {
          z[i] = Infinity;
          if (rgbaData[k + 3] > aMin) fringe.push(i);
        }
      }
    }
    for (let pass = 0; pass < 2 && fringe.length > 0; pass++) {
      const m = fringe.length;
      const vals = new Float32Array(m);
      let changed = false;
      const nextFringe = pass === 0 ? [] : null;
      for (let k = 0; k < m; k++) {
        const i = fringe[k];
        const y = (i / w) | 0;
        const x = i - y * w;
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
        vals[k] = best;
        if (best < 1e30) changed = true;
        else if (nextFringe) nextFringe.push(i);
      }
      if (!changed) break;
      for (let k = 0; k < m; k++) {
        if (vals[k] < 1e30) z[fringe[k]] = vals[k];
      }
      fringe = nextFringe || [];
    }
    return z;
  }

  // Exact PIL-compatible bilinear upscale for half-res W4 M1 masks (srcW x srcH -> dstW x dstH)
  function upscaleBilinearRgba(src, sw, sh, dw, dh) {
    const out = new Uint8ClampedArray(dw * dh * 4);
    const sxScale = sw / dw, syScale = sh / dh;
    for (let y = 0; y < dh; y++) {
      const fy = Math.max(0, Math.min(sh - 1, (y + 0.5) * syScale - 0.5));
      const y0 = Math.floor(fy), y1 = Math.min(sh - 1, y0 + 1), wy = fy - y0;
      const r0 = y0 * sw, r1 = y1 * sw, dRow = y * dw;
      for (let x = 0; x < dw; x++) {
        const fx = Math.max(0, Math.min(sw - 1, (x + 0.5) * sxScale - 0.5));
        const x0 = Math.floor(fx), x1 = Math.min(sw - 1, x0 + 1), wx = fx - x0;
        const i00 = (r0 + x0) * 4, i10 = (r0 + x1) * 4, i01 = (r1 + x0) * 4, i11 = (r1 + x1) * 4;
        const o4 = (dRow + x) * 4;
        const w00 = (1 - wx) * (1 - wy), w10 = wx * (1 - wy), w01 = (1 - wx) * wy, w11 = wx * wy;
        out[o4] = Math.round(src[i00] * w00 + src[i10] * w10 + src[i01] * w01 + src[i11] * w11);
        out[o4 + 1] = Math.round(src[i00 + 1] * w00 + src[i10 + 1] * w10 + src[i01 + 1] * w01 + src[i11 + 1] * w11);
        out[o4 + 2] = 0; // W4 CHANNEL_SPEC: B strictly zero on stone bridge
        out[o4 + 3] = 255;
      }
    }
    return out;
  }

  function upscaleBilinearL8(src, sw, sh, dw, dh) {
    const out = new Uint8Array(dw * dh);
    const sxScale = sw / dw, syScale = sh / dh;
    for (let y = 0; y < dh; y++) {
      const fy = Math.max(0, Math.min(sh - 1, (y + 0.5) * syScale - 0.5));
      const y0 = Math.floor(fy), y1 = Math.min(sh - 1, y0 + 1), wy = fy - y0;
      const r0 = y0 * sw, r1 = y1 * sw, dRow = y * dw;
      for (let x = 0; x < dw; x++) {
        const fx = Math.max(0, Math.min(sw - 1, (x + 0.5) * sxScale - 0.5));
        const x0 = Math.floor(fx), x1 = Math.min(sw - 1, x0 + 1), wx = fx - x0;
        const v = src[r0 + x0] * (1 - wx) * (1 - wy) + src[r0 + x1] * wx * (1 - wy) +
                  src[r1 + x0] * (1 - wx) * wy + src[r1 + x1] * wx * wy;
        out[dRow + x] = Math.round(v);
      }
    }
    return out;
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

  // Exact W4 Linear Rec.709 Bridge Facade Multi-Timescale Weathering (matching step2_build_w4_facade_and_eval.py!)
  function applyW4FacadeCpu(dstU8, dstLin, baseU8, roi, rgbaFull, wlFull, mat, rainWetness, dryTimeMin, age, maintenance) {
    const [rx0, ry0, rw, rh] = roi;
    const tNorm = Math.max(0, Math.min(1, dryTimeMin / 90));
    const endFade = 1 - smoothstep(0.92, 1.0, tNorm);
    const rainActive = rainWetness > 1e-6 && tNorm < 1.0;
    const ageActive = age > 1e-6;
    if (!rainActive && !ageActive) return;

    const sg = mat.shadow_floor_guard;
    const sgKnee = mat.shadow_guard_knee_lin;
    const evapB = tNorm * mat.rain_evap_rate;
    const rCapBase = mat.rain_capacity_base;
    const rCapScale = mat.rain_capacity_scale;
    const rFrontW = mat.rain_front_width;
    const rDarkMax = mat.rain_darken_max;
    const rSatBoost = mat.rain_sat_boost;
    const coolR = mat.rain_cool_tint[0], coolG = mat.rain_cool_tint[1], coolB = mat.rain_cool_tint[2];

    const mUp = mat.maint_scrub_upper;
    const mWl = mat.maint_scrub_waterline;
    const gDark = mat.grime_darken_max;
    const moDark = mat.moss_darken_max;
    const gtR = mat.grime_tint_rgb[0], gtG = mat.grime_tint_rgb[1], gtB = mat.grime_tint_rgb[2];
    const mtR = mat.moss_tint_rgb[0], mtG = mat.moss_tint_rgb[1], mtB = mat.moss_tint_rgb[2];

    for (let y = 0; y < rh; y++) {
      const gyRow = (ry0 + y) * IMG_W + rx0;
      const mRow = y * rw;
      for (let x = 0; x < rw; x++) {
        const mi = mRow + x;
        const m4 = mi * 4;
        const aU8 = rgbaFull[m4 + 3];
        if (aU8 === 0) continue;
        const A = aU8 / 255;
        const Rch = rgbaFull[m4] / 255;
        const Gch = rgbaFull[m4 + 1] / 255;
        const wlP = wlFull ? (wlFull[mi] / 255) : 0;

        const gi = gyRow + x;
        const b4 = gi * 4;
        const br = SRGB_TO_LIN[baseU8[b4]];
        const bg = SRGB_TO_LIN[baseU8[b4 + 1]];
        const bb = SRGB_TO_LIN[baseU8[b4 + 2]];
        const lumB = 0.2126 * br + 0.7152 * bg + 0.0722 * bb;
        const sGuard = sg + (1 - sg) * Math.max(0, Math.min(1, lumB / sgKnee));

        let Wrain = 0;
        if (rainActive) {
          const cap = rCapBase + rCapScale * Gch;
          const dryFront = smoothstep(0, rFrontW, cap - evapB);
          const wetInit = Math.min(1, Gch * 1.12);
          Wrain = Math.max(0, Math.min(1, rainWetness * wetInit * dryFront * endFade));
        }

        const scrub = mUp * (1 - wlP) + mWl * wlP;
        const maintRemain = Math.max(0.08, Math.min(1.0, 1.0 - maintenance * scrub));
        const Leff = Math.max(0, Math.min(1, age * Rch * maintRemain));

        const mossW = Math.min(1, wlP * 1.15);
        const grimeDk = gDark * (1 - mossW) + moDark * mossW;
        const ltTR = gtR * (1 - mossW) + mtR * mossW;
        const ltTG = gtG * (1 - mossW) + mtG * mossW;
        const ltTB = gtB * (1 - mossW) + mtB * mossW;

        const ltAtten = Math.max(0.24, Math.min(1.0, 1.0 - grimeDk * Leff * sGuard));
        const tLt = Math.max(0, Math.min(0.72, 0.68 * Leff));
        const cLtR = br * ltAtten * (1 - tLt + ltTR * tLt);
        const cLtG = bg * ltAtten * (1 - tLt + ltTG * tLt);
        const cLtB = bb * ltAtten * (1 - tLt + ltTB * tLt);

        const lumLt = 0.2126 * cLtR + 0.7152 * cLtG + 0.0722 * cLtB;
        const rAtten = Math.max(0.25, Math.min(1.0, 1.0 - rDarkMax * Wrain * sGuard));
        const sat = 1.0 + rSatBoost * Wrain;
        const tR = 0.42 * Wrain;
        let cwR = (lumLt + (cLtR - lumLt) * sat) * rAtten * (1 - tR + coolR * tR);
        let cwG = (lumLt + (cLtG - lumLt) * sat) * rAtten * (1 - tR + coolG * tR);
        let cwB = (lumLt + (cLtB - lumLt) * sat) * rAtten * (1 - tR + coolB * tR);
        cwR = cwR < 0 ? 0 : (cwR > 1 ? 1 : cwR);
        cwG = cwG < 0 ? 0 : (cwG > 1 ? 1 : cwG);
        cwB = cwB < 0 ? 0 : (cwB > 1 ? 1 : cwB);

        const outR = br * (1 - A) + cwR * A;
        const outG = bg * (1 - A) + cwG * A;
        const outB = bb * (1 - A) + cwB * A;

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

  // Exact IEEE-754 float32 sRGB encode + banker's rint matching numpy float32 lin_to_srgb_u8 bit-for-bit
  function linToU8ExactF32(v) {
    const f = Math.fround;
    const c = v <= 0 ? 0 : (v >= 1 ? 1 : f(v));
    const s = c <= f(0.0031308) ? f(f(12.92) * c) : f(f(f(1.055) * f(Math.pow(c > 1e-12 ? c : 1e-12, f(1 / 2.4)))) - f(0.055));
    const x = f(s * 255);
    const fl = Math.floor(x);
    const frac = x - fl;
    let r;
    if (frac > 0.5) r = fl + 1;
    else if (frac < 0.5) r = fl;
    else r = (fl & 1) === 0 ? fl : fl + 1;
    return r < 0 ? 0 : (r > 255 ? 255 : r);
  }
  function smoothstepF32(e0, e1, x) {
    const f = Math.fround;
    let t = f(f(x - e0) / f(e1 - e0));
    if (t < 0) t = 0; else if (t > 1) t = 1;
    return f(f(t * t) * f(3 - f(2 * t)));
  }

  // Exact E8-L4 W5 Linear Rec.709 Indoor Dust (R) -> Bronze Oxidation (B) -> Harbor Damp (G)
  // Driven by ONE single RGBA8 mask (0 LSB on A==0 protected exterior/flame & 0 LSB on non-metal B==0 when toggling B!)
  // Uses IEEE-754 float32 (Math.fround) to match E8-L4 numpy float32 reference strictly at 0 LSB across all 1,016,064 px.
  function applyW5L4WeatheringCpu(dstU8, dstLin, baseU8, baseLin, maskRgba, mp, dustLoad, dampLoad, metalAge, maintenance, enableB) {
    dstU8.set(baseU8);
    dstLin.set(baseLin);
    const active = (dustLoad > 1e-6) || (dampLoad > 1e-6) || ((metalAge > 1e-6) && enableB);
    if (!active) return;

    const f = Math.fround;
    const inv255 = f(1 / 255);
    const cR = f(0.2126), cG = f(0.7152), cB = f(0.0722);
    const sg = f(mp.shadow_floor_guard);
    const omSg = f(1 - mp.shadow_floor_guard);
    const sgKnee = f(mp.shadow_guard_knee_lin);
    const sootDarkMax = f(mp.soot_darken_max);
    const sootStr = f(mp.soot_tint_strength);
    const stR = f(mp.soot_tint_rgb[0]), stG = f(mp.soot_tint_rgb[1]), stB = f(mp.soot_tint_rgb[2]);
    const rDarkMax = f(mp.rain_darken_max);
    const rSatBoost = f(mp.rain_sat_boost);
    const rtR = f(mp.rain_cool_tint[0]), rtG = f(mp.rain_cool_tint[1]), rtB = f(mp.rain_cool_tint[2]);
    const mTarnDk = f(mp.metal_tarnish_darken);
    const mtR = f(mp.metal_tarnish_tint_rgb[0]), mtG = f(mp.metal_tarnish_tint_rgb[1]), mtB = f(mp.metal_tarnish_tint_rgb[2]);
    const patR = f(mp.metal_patina_rgb_lin[0]), patG = f(mp.metal_patina_rgb_lin[1]), patB = f(mp.metal_patina_rgb_lin[2]);
    const patMax = f(mp.metal_patina_max_blend);
    const patLo = f(mp.metal_patina_b_lo);
    const patHi = f(mp.metal_patina_b_hi);
    const mScrub = f(mp.metal_maint_scrub);

    const dustF = f(dustLoad), dampF = f(dampLoad), ageF = f(metalAge), maintF = f(maintenance);
    const mRemR = f(Math.max(0.14, Math.min(1.0, 1.0 - maintenance * 0.78)));
    const mRemG = f(Math.max(0.05, Math.min(1.0, 1.0 - maintenance * 0.90)));
    const c022 = f(0.22), c072 = f(0.72), c045 = f(0.45), c055 = f(0.55), c025 = f(0.25), c040 = f(0.40);
    const c066 = f(0.66), c088 = f(0.88), c145 = f(1.45), c014 = f(0.14), c020 = f(0.20);
    const n = IMG_W * IMG_H;

    for (let i = 0; i < n; i++) {
      const m4 = i << 2;
      const aU8 = maskRgba[m4 + 3];
      if (aU8 === 0) continue;
      const A = f(aU8 / 255);
      const omA = f(1 - A);
      const Rch = f(maskRgba[m4] / 255);
      const Gch = f(maskRgba[m4 + 1] / 255);
      const bU8 = maskRgba[m4 + 2];

      const br = SRGB_TO_LIN[baseU8[m4]];
      const bg = SRGB_TO_LIN[baseU8[m4 + 1]];
      const bb = SRGB_TO_LIN[baseU8[m4 + 2]];
      const lumB = f(f(f(cR * br) + f(cG * bg)) + f(cB * bb));
      let lNorm = f(lumB / sgKnee);
      if (lNorm < 0) lNorm = 0; else if (lNorm > 1) lNorm = 1;
      const sGuard = f(sg + f(omSg * lNorm));

      // 1) Long-term indoor dust & lamp soot (R)
      let dustEff = f(f(dustF * Rch) * mRemR);
      if (dustEff < 0) dustEff = 0; else if (dustEff > 1) dustEff = 1;
      let sAtt = f(1 - f(f(sootDarkMax * dustEff) * sGuard));
      if (sAtt < c022) sAtt = c022; else if (sAtt > 1) sAtt = 1;
      let tS = f(sootStr * dustEff);
      if (tS < 0) tS = 0; else if (tS > c072) tS = c072;
      const omTs = f(1 - tS);
      const cSootR = f(f(br * sAtt) * f(omTs + f(stR * tS)));
      const cSootG = f(f(bg * sAtt) * f(omTs + f(stG * tS)));
      const cSootB = f(f(bb * sAtt) * f(omTs + f(stB * tS)));

      // 2) Verifiable cast-bronze oxidation (strictly B > 0 ONLY!)
      let cLtR = cSootR, cLtG = cSootG, cLtB = cSootB;
      if (enableB && bU8 > 0) {
        const Bch = f(bU8 / 255);
        const crevProt = smoothstepF32(c066, c088, Bch);
        const effScrub = f(mScrub * f(c145 - f(c088 * crevProt)));
        let mRemB = f(1 - f(maintF * effScrub));
        if (mRemB < c014) mRemB = c014; else if (mRemB > 1) mRemB = 1;
        let oxEff = f(f(ageF * Bch) * mRemB);
        if (oxEff < 0) oxEff = 0; else if (oxEff > 1) oxEff = 1;
        let tAtt = f(1 - f(f(mTarnDk * oxEff) * sGuard));
        if (tAtt < c045) tAtt = c045; else if (tAtt > 1) tAtt = 1;
        const tM = f(c055 * oxEff);
        const omTm = f(1 - tM);
        const cTarnR = f(f(cSootR * tAtt) * f(omTm + f(mtR * tM)));
        const cTarnG = f(f(cSootG * tAtt) * f(omTm + f(mtG * tM)));
        const cTarnB = f(f(cSootB * tAtt) * f(omTm + f(mtB * tM)));
        const patW = f(f(smoothstepF32(patLo, patHi, Bch) * smoothstepF32(c020, c088, oxEff)) * patMax);
        const omPw = f(1 - patW);
        cLtR = f(f(cTarnR * omPw) + f(patR * patW));
        cLtG = f(f(cTarnG * omPw) + f(patG * patW));
        cLtB = f(f(cTarnB * omPw) + f(patB * patW));
      }

      // 3) Short-term doorway harbor damp / oil trace (G)
      let dampEff = f(f(dampF * Gch) * mRemG);
      if (dampEff < 0) dampEff = 0; else if (dampEff > 1) dampEff = 1;
      const lumLt = f(f(f(cR * cLtR) + f(cG * cLtG)) + f(cB * cLtB));
      let rAtt = f(1 - f(f(rDarkMax * dampEff) * sGuard));
      if (rAtt < c025) rAtt = c025; else if (rAtt > 1) rAtt = 1;
      const sat = f(1 + f(rSatBoost * dampEff));
      const tR = f(c040 * dampEff);
      const omTr = f(1 - tR);
      let cWetR = f(f(f(lumLt + f(f(cLtR - lumLt) * sat)) * rAtt) * f(omTr + f(rtR * tR)));
      let cWetG = f(f(f(lumLt + f(f(cLtG - lumLt) * sat)) * rAtt) * f(omTr + f(rtG * tR)));
      let cWetB = f(f(f(lumLt + f(f(cLtB - lumLt) * sat)) * rAtt) * f(omTr + f(rtB * tR)));
      if (cWetR < 0) cWetR = 0; else if (cWetR > 1) cWetR = 1;
      if (cWetG < 0) cWetG = 0; else if (cWetG > 1) cWetG = 1;
      if (cWetB < 0) cWetB = 0; else if (cWetB > 1) cWetB = 1;

      const outR = f(f(br * omA) + f(cWetR * A));
      const outG = f(f(bg * omA) + f(cWetG * A));
      const outB = f(f(bb * omA) + f(cWetB * A));

      const uR = linToU8ExactF32(outR);
      const uG = linToU8ExactF32(outG);
      const uB = linToU8ExactF32(outB);
      dstU8[m4] = uR; dstU8[m4 + 1] = uG; dstU8[m4 + 2] = uB; dstU8[m4 + 3] = 255;
      const p3 = i * 3;
      dstLin[p3] = SRGB_TO_LIN[uR];
      dstLin[p3 + 1] = SRGB_TO_LIN[uG];
      dstLin[p3 + 2] = SRGB_TO_LIN[uB];
    }
  }

  // ===========================================================================
  // WINDOWS D3D11 SAFE MULTI-PASS WEBGL2 SHADERS (STRICTLY <= 16 SAMPLERS/PASS!)
  //   Pass 0 (packMasksProg):     3 samplers  (uDeckMask, uShadowMask, uWaterMask)
  //   Pass 1 (staticWeatherProg): 6 samplers  (uPlate, uWetStone, uWetWood, uW4Bridge, uW4Waterline, uW4Writable)
  //   Pass 2 (dynCompProg):      14 samplers  (uBasePlate, uStaticRg16, uStaticMasks, uDeckAlpha, uRole2Shadow,
  //                                            uWaterRgba, uShipRgba/16, uWorkerRgba/16, uCrateRgba/16, uRole2Rgba/16)
  //   Pass 3 (l4WarehouseProg):   7 samplers  (uPlate, uStatRg16, uFloorRecv, uFloorShadow, uActorRgba, uActorRg16, uW5Mask)
  //   Pass 4 (g1OceanProg):       5 samplers  (uOceanPlate, uOceanStatRg16, uOceanShadow, uOceanActorRgba, uOceanActorRg16)
  // ===========================================================================
  const VS_SRC = `#version 300 es
  precision highp float;
  const vec2 POS[3] = vec2[3](vec2(-1.0, -1.0), vec2(3.0, -1.0), vec2(-1.0, 3.0));
  void main() { gl_Position = vec4(POS[gl_VertexID], 0.0, 1.0); }`;

  // PASS 0: Pack 3 static binary masks into 1 RGBA8 texture (3 samplers <= 16)
  const FS_PACK_MASKS = `#version 300 es
  precision highp float;
  out vec4 fragColor;
  uniform sampler2D uDeckMask, uShadowMask, uWaterMask;
  void main() {
    ivec2 p = ivec2(int(gl_FragCoord.x), int(gl_FragCoord.y));
    float d = texelFetch(uDeckMask, p, 0).r;
    float s = texelFetch(uShadowMask, p, 0).r;
    float w = texelFetch(uWaterMask, p, 0).r;
    fragColor = vec4(d, s, w, 1.0);
  }`;

  // PASS 1: Static Plate + Layer 0a (W4 Bridge Facade) + Layer 0b (W3b Surface Wetness) -> cached FBO (6 samplers <= 16)
  const FS_STATIC_WEATHER = `#version 300 es
  precision highp float;
  precision highp int;
  out vec4 fragColor;

  uniform sampler2D uPlate, uWetStone, uWetWood, uW4Bridge, uW4Waterline, uW4Writable;
  uniform ivec4 uWetStoneRoi, uWetWoodRoi, uW4Roi;
  uniform int uEnableWet, uWoodUseConstRgb, uEnableW4, uW4HalfRes;
  uniform vec3 uWoodConstRgb;
  uniform float uRainWetness, uDryTimeMin, uW4Age, uW4Maint;

  uniform vec4 uStoneP0, uStoneP1, uStoneP2;
  uniform vec4 uWoodP0, uWoodP1, uWoodP2;
  // W4 material uniforms
  uniform vec4 uW4P0; // grime_darken_max, moss_darken_max, maint_scrub_upper, maint_scrub_waterline
  uniform vec4 uW4P1; // rain_evap_rate, rain_capacity_base, rain_capacity_scale, rain_front_width
  uniform vec4 uW4P2; // rain_darken_max, rain_sat_boost, shadow_floor_guard, shadow_guard_knee_lin
  uniform vec3 uW4GrimeTint, uW4MossTint, uW4CoolTint;

  float srgbToLinCh(float s) { return s <= 0.04045 ? (s / 12.92) : pow((s + 0.055) / 1.055, 2.4); }
  vec3 srgbToLin(vec3 c) { return vec3(srgbToLinCh(c.r), srgbToLinCh(c.g), srgbToLinCh(c.b)); }
  float linToSrgbCh(float x) {
    float c = clamp(x, 0.0, 1.0);
    return c <= 0.0031308 ? (c * 12.92) : (1.055 * pow(max(c, 1e-12), 1.0 / 2.4) - 0.055);
  }
  vec3 linToSrgb(vec3 c) { return vec3(linToSrgbCh(c.r), linToSrgbCh(c.g), linToSrgbCh(c.b)); }
  bool inRoi(ivec2 p, ivec4 r) { return p.x >= r.x && p.y >= r.y && p.x < r.x + r.z && p.y < r.y + r.w; }

  vec3 applySurfaceWet(vec3 baseLin, vec4 m, vec4 p0, vec4 p1, vec4 p2) {
    float A = m.a;
    if (A <= 0.0) return baseLin;
    float tNorm = clamp(uDryTimeMin / 90.0, 0.0, 1.0);
    float endFade = 1.0 - smoothstep(0.92, 1.0, tNorm);
    float ponding = m.r, edgeDrain = m.g, sunExp = m.b;
    float retain = clamp(0.56 * ponding + 0.34 * (1.0 - sunExp) + 0.14 * edgeDrain * ponding, 0.0, 1.0);
    float capacity = p0.x + p0.y * retain;
    float dryFront = smoothstep(0.0, p0.z, capacity - tNorm * p0.w);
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

  vec3 applyW4Facade(vec3 baseLin, float Rch, float Gch, float A, float wlP) {
    if (A <= 0.0) return baseLin;
    float tNorm = clamp(uDryTimeMin / 90.0, 0.0, 1.0);
    float endFade = 1.0 - smoothstep(0.92, 1.0, tNorm);
    float lumB = dot(baseLin, vec3(0.2126, 0.7152, 0.0722));
    float sGuard = uW4P2.z + (1.0 - uW4P2.z) * clamp(lumB / uW4P2.w, 0.0, 1.0);

    float Wrain = 0.0;
    if (uRainWetness > 1e-6 && tNorm < 1.0) {
      float cap = uW4P1.y + uW4P1.z * Gch;
      float dryFront = smoothstep(0.0, uW4P1.w, cap - tNorm * uW4P1.x);
      float wetInit = clamp(Gch * 1.12, 0.0, 1.0);
      Wrain = clamp(uRainWetness * wetInit * dryFront * endFade, 0.0, 1.0);
    }

    float scrub = mix(uW4P0.z, uW4P0.w, wlP);
    float maintRemain = clamp(1.0 - uW4Maint * scrub, 0.08, 1.0);
    float Leff = clamp(uW4Age * Rch * maintRemain, 0.0, 1.0);

    float mossW = clamp(wlP * 1.15, 0.0, 1.0);
    float grimeDk = mix(uW4P0.x, uW4P0.y, mossW);
    vec3 ltTint = mix(uW4GrimeTint, uW4MossTint, mossW);
    float ltAtten = clamp(1.0 - grimeDk * Leff * sGuard, 0.24, 1.0);
    float tLt = clamp(0.68 * Leff, 0.0, 0.72);
    vec3 cLt = baseLin * ltAtten * mix(vec3(1.0), ltTint, tLt);

    float lumLt = dot(cLt, vec3(0.2126, 0.7152, 0.0722));
    float rAtten = clamp(1.0 - uW4P2.x * Wrain * sGuard, 0.25, 1.0);
    float sat = 1.0 + uW4P2.y * Wrain;
    float tR = 0.42 * Wrain;
    vec3 cWet = clamp((vec3(lumLt) + (cLt - vec3(lumLt)) * sat) * rAtten * mix(vec3(1.0), uW4CoolTint, tR), 0.0, 1.0);
    return mix(baseLin, cWet, A);
  }

  void main() {
    // Top-down FBO coordinates matching uPlate texel layout directly!
    ivec2 p = ivec2(int(gl_FragCoord.x), int(gl_FragCoord.y));
    vec3 plateSrgb = texelFetch(uPlate, p, 0).rgb;

    bool wetOn = (uEnableWet != 0 && uRainWetness > 1e-6 && uDryTimeMin < 90.0);
    bool w4On = (uEnableW4 != 0) && ((uRainWetness > 1e-6 && uDryTimeMin < 90.0) || uW4Age > 1e-6);
    bool inW4 = w4On && inRoi(p, uW4Roi);
    bool inWetS = wetOn && inRoi(p, uWetStoneRoi);
    bool inWetW = wetOn && inRoi(p, uWetWoodRoi);

    if (!(inW4 || inWetS || inWetW)) {
      fragColor = vec4(plateSrgb, 1.0);
      return;
    }

    vec3 col = srgbToLin(plateSrgb);

    // Layer 0a: W4 Stone Bridge Facade Weathering (strictly disjoint from W3b!)
    if (inW4) {
      ivec2 bp = p - uW4Roi.xy;
      float A = 0.0, Rch = 0.0, Gch = 0.0, wlP = 0.0;
      if (uW4HalfRes != 0) {
        A = texelFetch(uW4Writable, bp, 0).r;
        if (A > 0.0) {
          vec2 uv = (vec2(bp) + 0.5) / vec2(uW4Roi.zw);
          vec4 rg = texture(uW4Bridge, uv);
          Rch = rg.r; Gch = rg.g;
          wlP = texture(uW4Waterline, uv).r;
        }
      } else {
        vec4 m = texelFetch(uW4Bridge, bp, 0);
        A = m.a; Rch = m.r; Gch = m.g;
        if (A > 0.0) wlP = texelFetch(uW4Waterline, bp, 0).r;
      }
      if (A > 0.0) col = applyW4Facade(col, Rch, Gch, A, wlP);
    }

    // Layer 0b: W3b Surface Wetness (stone quay + wooden jetty)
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

    fragColor = vec4(linToSrgb(col), 1.0);
  }`;

  // PASS 2: Dynamic Composite (max() T3 Shadow Union + Water + 4-Actor Depth Sort) -> 14 samplers (<= 16 D3D11!)
  const FS_DYN_COMP = `#version 300 es
  precision highp float;
  precision highp int;
  out vec4 fragColor;

  uniform sampler2D uBasePlate, uStaticRg16, uStaticMasks;
  uniform sampler2D uDeckAlpha, uRole2Shadow, uWaterRgba;
  uniform sampler2D uShipRgba, uShipRg16, uWorkerRgba, uWorkerRg16, uCrateRgba, uCrateRg16, uRole2Rgba, uRole2Rg16;

  uniform ivec2 uRes;
  uniform ivec4 uDeckRoi, uWaterRoi, uShipRoi, uWorkerRoi, uCrateRoi, uRole2Roi;
  uniform int uCamKind; // 0=Work, 1=Lookback, 2=Shelter
  uniform int uEnableBg, uEnableDeck, uEnableRole2Shadow, uEnableWater, uEnableShip, uEnableWorker, uEnableCrate, uEnableRole2;
  uniform int uDeckMode, uNeighbor8;
  uniform float uAaAlphaMin;
  uniform vec3 uDeckTint, uShadowFloor;

  float srgbToLinCh(float s) { return s <= 0.04045 ? (s / 12.92) : pow((s + 0.055) / 1.055, 2.4); }
  vec3 srgbToLin(vec3 c) { return vec3(srgbToLinCh(c.r), srgbToLinCh(c.g), srgbToLinCh(c.b)); }
  float linToSrgbCh(float x) {
    float c = clamp(x, 0.0, 1.0);
    return c <= 0.0031308 ? (c * 12.92) : (1.055 * pow(max(c, 1e-12), 1.0 / 2.4) - 0.055);
  }
  vec3 linToSrgb(vec3 c) { return vec3(linToSrgbCh(c.r), linToSrgbCh(c.g), linToSrgbCh(c.b)); }
  bool inRoi(ivec2 p, ivec4 r) { return p.x >= r.x && p.y >= r.y && p.x < r.x + r.z && p.y < r.y + r.w; }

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
  void sampleActor(sampler2D rT, sampler2D zT, ivec4 roi, ivec2 p, float sZ, float prio, bool n8, out float oK, out vec4 oC) {
    oK = 1e9; oC = vec4(0.0);
    ivec2 rp = p - roi.xy;
    vec4 raw = texelFetch(rT, rp, 0);
    if (raw.a <= 0.0) return;
    float az = filled2PassZ(rT, zT, rp, roi.zw, n8);
    if (az <= sZ + 0.008) { oK = az + prio * 0.0001; oC = vec4(srgbToLin(raw.rgb), raw.a); }
  }

  void main() {
    ivec2 p = ivec2(int(gl_FragCoord.x), uRes.y - 1 - int(gl_FragCoord.y));
    vec3 plateSrgb = (uEnableBg != 0) ? texelFetch(uBasePlate, p, 0).rgb : vec3(0.0);

    bool inDeck = ((uEnableDeck != 0 || uEnableRole2Shadow != 0) && inRoi(p, uDeckRoi));
    bool inWater = (uEnableWater != 0 && uEnableShip != 0) && inRoi(p, uWaterRoi);
    bool inShip = (uEnableShip != 0) && inRoi(p, uShipRoi);
    bool inWorker = (uEnableWorker != 0) && inRoi(p, uWorkerRoi);
    bool inCrate = (uEnableCrate != 0) && inRoi(p, uCrateRoi);
    bool inRole2 = (uEnableRole2 != 0) && inRoi(p, uRole2Roi);

    if (!(inDeck || inWater || inShip || inWorker || inCrate || inRole2)) {
      fragColor = vec4(plateSrgb, 1.0);
      return;
    }

    vec3 col = srgbToLin(plateSrgb);

    if (uCamKind == 2) {
      // Cam_M4_Shelter exact order: plate+wet -> water_b -> deck_shadow_c -> actors (Role2 auto-hidden)
      if (inWater) {
        vec4 wr = texelFetch(uWaterRgba, p - uWaterRoi.xy, 0);
        if (wr.a > 0.0) col = col * (1.0 - wr.a) + srgbToLin(wr.rgb) * wr.a;
      }
      if (inDeck && uEnableDeck != 0) {
        vec4 sr = texelFetch(uDeckAlpha, p - uDeckRoi.xy, 0);
        if (sr.a > 0.0) col = col * (1.0 - sr.a) + srgbToLin(sr.rgb) * sr.a;
      }
    } else {
      vec3 masks = (inDeck || inWater) ? texelFetch(uStaticMasks, p, 0).rgb : vec3(0.0);
      // Layer 1: Pixel-wise max(porter_T3, role2_T3) deck shadow union (zero double-darkening!)
      if (inDeck && masks.r > 0.5 && masks.g <= 0.5) {
        ivec2 dp = p - uDeckRoi.xy;
        float a1 = (uEnableDeck != 0) ? texelFetch(uDeckAlpha, dp, 0).r : 0.0;
        float a2 = (uEnableRole2Shadow != 0) ? texelFetch(uRole2Shadow, dp, 0).r : 0.0;
        float a = max(a1, a2);
        if (a > 0.0) col = col * (1.0 - a) + ((uDeckMode == 1) ? (col * uDeckTint) : uShadowFloor) * a;
      }
      // Layer 2: Dynamic water V2
      if (inWater && masks.b > 0.5) {
        vec4 wr = texelFetch(uWaterRgba, p - uWaterRoi.xy, 0);
        if (wr.a > 0.0) col = col * (1.0 - wr.a) + srgbToLin(wr.rgb) * wr.a;
      }
    }

    // Layer 3: 4-Actor True Depth Sorting (crate=0, worker=1, role2=1.5, ship=2)
    if (inShip || inWorker || inCrate || inRole2) {
      float sZ = decodeZ(uStaticRg16, p);
      bool n8 = (uNeighbor8 != 0);
      float k0 = 1e9, k1 = 1e9, k2 = 1e9, k3 = 1e9;
      vec4 c0 = vec4(0.0), c1 = vec4(0.0), c2 = vec4(0.0), c3 = vec4(0.0);
      if (inShip) sampleActor(uShipRgba, uShipRg16, uShipRoi, p, sZ, 2.0, n8, k0, c0);
      if (inWorker) sampleActor(uWorkerRgba, uWorkerRg16, uWorkerRoi, p, sZ, 1.0, n8, k1, c1);
      if (inCrate) sampleActor(uCrateRgba, uCrateRg16, uCrateRoi, p, sZ, 0.0, n8, k2, c2);
      if (inRole2) sampleActor(uRole2Rgba, uRole2Rg16, uRole2Roi, p, sZ, 1.5, n8, k3, c3);
      if (c0.a > 0.0 || c1.a > 0.0 || c2.a > 0.0 || c3.a > 0.0) {
        float kt; vec4 ct;
        // 5-comparison optimal 4-element sorting network
        if (k0 > k1) { kt = k0; k0 = k1; k1 = kt; ct = c0; c0 = c1; c1 = ct; }
        if (k2 > k3) { kt = k2; k2 = k3; k3 = kt; ct = c2; c2 = c3; c3 = ct; }
        if (k0 > k2) { kt = k0; k0 = k2; k2 = kt; ct = c0; c0 = c2; c2 = ct; }
        if (k1 > k3) { kt = k1; k1 = k3; k3 = kt; ct = c1; c1 = c3; c3 = ct; }
        if (k1 > k2) { kt = k1; k1 = k2; k2 = kt; ct = c1; c1 = c2; c2 = ct; }
        vec3 fg = vec3(0.0); float tr = 1.0;
        if (c0.a > 0.0) { fg += (tr * c0.a) * c0.rgb; tr *= (1.0 - c0.a); }
        if (c1.a > 0.0) { fg += (tr * c1.a) * c1.rgb; tr *= (1.0 - c1.a); }
        if (c2.a > 0.0) { fg += (tr * c2.a) * c2.rgb; tr *= (1.0 - c2.a); }
        if (c3.a > 0.0) { fg += (tr * c3.a) * c3.rgb; tr *= (1.0 - c3.a); }
        col = fg + tr * col;
      }
    }
    fragColor = vec4(linToSrgb(col), 1.0);
  }`;

  // ===========================================================================
  // PASS 3: L4 WAREHOUSE + E8-L4 SINGLE-RGBA8 W5 BRONZE B (7 Samplers <= 16 D3D11!)
  //   0:uPlate, 1:uStatRg16, 2:uFloorRecv, 3:uFloorShadow, 4:uActorRgba, 5:uActorRg16, 6:uW5Mask
  // ===========================================================================
  const FS_L4_WAREHOUSE = `#version 300 es
  precision highp float;
  precision highp int;
  out vec4 fragColor;

  uniform sampler2D uPlate;
  uniform sampler2D uStatRg16;
  uniform sampler2D uFloorRecv;
  uniform sampler2D uFloorShadow;
  uniform sampler2D uActorRgba;
  uniform sampler2D uActorRg16;
  uniform sampler2D uW5Mask;

  uniform ivec2 uRes;
  uniform ivec4 uShadowRoi;
  uniform ivec4 uActorRoi;
  uniform int uEnableBg;
  uniform int uEnableShadow;
  uniform int uEnableActor;
  uniform int uEnableW5;
  uniform int uW5EnableB;
  uniform vec4 uW5Loads; // dustLoad, dampLoad, metalAge, maintenance
  uniform float uDepthStep;
  uniform float uDepthEps;

  vec3 srgbToLin(vec3 c) {
    vec3 lo = c / 12.92;
    vec3 hi = pow((c + 0.055) / 1.055, vec3(2.4));
    return mix(hi, lo, lessThanEqual(c, vec3(0.04045)));
  }
  vec3 linToSrgb(vec3 x) {
    vec3 c = clamp(x, 0.0, 1.0);
    vec3 lo = c * 12.92;
    vec3 hi = 1.055 * pow(max(c, vec3(1e-8)), vec3(1.0 / 2.4)) - 0.055;
    return mix(hi, lo, lessThanEqual(c, vec3(0.0031308)));
  }
  float decDepth(vec4 px) {
    int r = int(floor(px.r * 255.0 + 0.5));
    int g = int(floor(px.g * 255.0 + 0.5));
    int q = (r << 8) | g;
    return (q > 0 && q < 65535) ? float(q) * uDepthStep : 1e6;
  }
  int decId(vec4 px) {
    return int(floor(px.b * 255.0 + 0.5));
  }

  vec3 applyW5L4(vec3 linBase, vec4 wm) {
    float A = wm.a;
    if (A <= 0.0) return linBase;
    float dustLoad = uW5Loads.x;
    float dampLoad = uW5Loads.y;
    float metalAge = uW5Loads.z;
    float maint = uW5Loads.w;
    bool activeW5 = (dustLoad > 1e-6) || (dampLoad > 1e-6) || ((metalAge > 1e-6) && (uW5EnableB != 0));
    if (!activeW5) return linBase;

    float lumB = dot(linBase, vec3(0.2126, 0.7152, 0.0722));
    float sGuard = 0.28 + 0.72 * clamp(lumB / 0.14, 0.0, 1.0);

    // 1) R: Indoor dust & oil-lamp soot
    float mRemR = clamp(1.0 - maint * 0.78, 0.14, 1.0);
    float dustEff = clamp(dustLoad * wm.r * mRemR, 0.0, 1.0);
    float sAtt = clamp(1.0 - 0.64 * dustEff * sGuard, 0.22, 1.0);
    float tS = clamp(0.55 * dustEff, 0.0, 0.72);
    vec3 cSoot = linBase * sAtt * mix(vec3(1.0), vec3(0.84, 0.82, 0.79), tS);

    // 2) B: Cast-bronze oxidation (strictly B > 0 ONLY -> 0 LSB on non-metal!)
    vec3 cLt = cSoot;
    if (uW5EnableB != 0 && wm.b > 0.0) {
      float Bch = wm.b;
      float crevProt = smoothstep(0.66, 0.88, Bch);
      float effScrub = 0.48 * (1.45 - 0.88 * crevProt);
      float oxEff = clamp(metalAge * Bch * clamp(1.0 - maint * effScrub, 0.14, 1.0), 0.0, 1.0);
      float tAtt = clamp(1.0 - 0.30 * oxEff * sGuard, 0.45, 1.0);
      float tM = 0.55 * oxEff;
      vec3 cTarn = cSoot * tAtt * mix(vec3(1.0), vec3(0.84, 0.80, 0.72), tM);
      float patW = smoothstep(0.56, 0.94, Bch) * smoothstep(0.20, 0.88, oxEff) * 0.44;
      cLt = mix(cTarn, vec3(0.042, 0.082, 0.062), patW);
    }

    // 3) G: Doorway harbor damp / oil stain
    float dampEff = clamp(dampLoad * wm.g * clamp(1.0 - maint * 0.90, 0.05, 1.0), 0.0, 1.0);
    float lumLt = dot(cLt, vec3(0.2126, 0.7152, 0.0722));
    float rAtt = clamp(1.0 - 0.44 * dampEff * sGuard, 0.25, 1.0);
    float sat = 1.0 + 0.20 * dampEff;
    float tR = 0.40 * dampEff;
    vec3 cWet = clamp((vec3(lumLt) + (cLt - vec3(lumLt)) * sat) * rAtt * mix(vec3(1.0), vec3(0.92, 0.96, 1.04), tR), 0.0, 1.0);
    vec3 linOut = mix(linBase, cWet, A);
    // Exact 8-bit sRGB plate quantization matching E8-L4 Step 4 static weathered plate
    vec3 qSrgb = floor(linToSrgb(linOut) * 255.0 + 0.5) / 255.0;
    return srgbToLin(qSrgb);
  }

  void main() {
    ivec2 gp = ivec2(int(gl_FragCoord.x), uRes.y - 1 - int(gl_FragCoord.y));
    vec3 col = vec3(0.0);
    if (uEnableBg != 0) {
      col = srgbToLin(texelFetch(uPlate, gp, 0).rgb);
      if (uEnableW5 != 0) {
        vec4 wm = texelFetch(uW5Mask, gp, 0);
        if (wm.a > 0.0) col = applyW5L4(col, wm);
      }
    }
    vec4 stPx = texelFetch(uStatRg16, gp, 0);
    float statZ = decDepth(stPx);
    int statId = decId(stPx);

    // Layer 1: Floor & wooden cargo bench differential shadow (strictly ID {21, 41} mask || ID 45 bench)
    if (uEnableShadow != 0) {
      ivec2 lp = gp - uShadowRoi.xy;
      if (lp.x >= 0 && lp.y >= 0 && lp.x < uShadowRoi.z && lp.y < uShadowRoi.w) {
        bool recvOk = (texelFetch(uFloorRecv, gp, 0).r >= 0.5) || (statId == 45);
        if (recvOk) {
          vec4 sh = texelFetch(uFloorShadow, lp, 0);
          if (sh.a > 0.0) {
            col = col * (1.0 - sh.a) + srgbToLin(sh.rgb) * sh.a;
          }
        }
      }
    }

    // Layer 2: Porter + Crate actor (Tier A or E8 Tier B) with exact 0-AA RG16+ID occlusion (3x3 min fill on idAct==0, eps=0.015m)
    if (uEnableActor != 0) {
      ivec2 lp = gp - uActorRoi.xy;
      if (lp.x >= 0 && lp.y >= 0 && lp.x < uActorRoi.z && lp.y < uActorRoi.w) {
        vec4 aRgba = texelFetch(uActorRgba, lp, 0);
        if (aRgba.a > 0.0) {
          vec4 zPx = texelFetch(uActorRg16, lp, 0);
          float zAct = decDepth(zPx);
          int idAct = decId(zPx);
          float zEff = zAct;
          if (idAct == 0) {
            float mn = 1e6;
            for (int dy = -1; dy <= 1; dy++) {
              int ny = lp.y + dy;
              if (ny < 0 || ny >= uActorRoi.w) continue;
              for (int dx = -1; dx <= 1; dx++) {
                int nx = lp.x + dx;
                if (nx < 0 || nx >= uActorRoi.z) continue;
                float nz = decDepth(texelFetch(uActorRg16, ivec2(nx, ny), 0));
                if (nz < mn) mn = nz;
              }
            }
            zEff = mn;
          }
          if (zEff <= statZ + uDepthEps) {
            col = col * (1.0 - aRgba.a) + srgbToLin(aRgba.rgb) * aRgba.a;
          }
        }
      }
    }

    fragColor = vec4(linToSrgb(col), 1.0);
  }`;

  // ===========================================================================
  // PASS 4: G1 DEEP-SEA OCEAN HARBOR COMPOSITOR (5 Samplers <= 16 D3D11 Hard Limit!)
  //   0:uOceanPlate, 1:uOceanStatRg16, 2:uOceanShadow, 3:uOceanActorRgba, 4:uOceanActorRg16
  // ===========================================================================
  const FS_G1_OCEAN = `#version 300 es
  precision highp float;
  precision highp int;
  out vec4 fragColor;

  uniform sampler2D uOceanPlate;
  uniform sampler2D uOceanStatRg16;
  uniform sampler2D uOceanShadow;
  uniform sampler2D uOceanActorRgba;
  uniform sampler2D uOceanActorRg16;

  uniform ivec2 uRes;
  uniform ivec4 uShadowRoi;
  uniform ivec4 uActorRoi;
  uniform int uEnableBg;
  uniform int uEnableShadow;
  uniform int uEnableActor;
  uniform float uDepthStep;
  uniform float uDepthEps;
  uniform vec3 uShadowTint;

  vec3 srgbToLin(vec3 c) {
    vec3 lo = c / 12.92;
    vec3 hi = pow((c + 0.055) / 1.055, vec3(2.4));
    return mix(hi, lo, lessThanEqual(c, vec3(0.04045)));
  }
  vec3 linToSrgb(vec3 x) {
    vec3 c = clamp(x, 0.0, 1.0);
    vec3 lo = c * 12.92;
    vec3 hi = 1.055 * pow(max(c, vec3(1e-8)), vec3(1.0 / 2.4)) - 0.055;
    return mix(hi, lo, lessThanEqual(c, vec3(0.0031308)));
  }
  float decOceanDepth(vec4 px) {
    int r = int(floor(px.r * 255.0 + 0.5));
    int g = int(floor(px.g * 255.0 + 0.5));
    int q = (r << 8) | g;
    return (q < 65535) ? float(q) * uDepthStep : 1e9;
  }
  int decOceanId(vec4 px) {
    return int(floor(px.b * 255.0 + 0.5));
  }

  void main() {
    ivec2 gp = ivec2(int(gl_FragCoord.x), uRes.y - 1 - int(gl_FragCoord.y));
    vec3 col = (uEnableBg != 0) ? srgbToLin(texelFetch(uOceanPlate, gp, 0).rgb) : vec3(0.0);

    // Layer 1: Height-attenuated pelagic seabed shadow tinted in deep indigo-teal
    if (uEnableShadow != 0) {
      ivec2 lp = gp - uShadowRoi.xy;
      if (lp.x >= 0 && lp.y >= 0 && lp.x < uShadowRoi.z && lp.y < uShadowRoi.w) {
        float sa = texelFetch(uOceanShadow, lp, 0).r;
        if (sa > 0.0) {
          col = col * (1.0 - sa) + (col * 0.35 + uShadowTint * 0.30) * sa;
        }
      }
    }

    // Layer 2: Non-humanoid deep-sea carrier with exact 0-AA RG16+ID occlusion (ID=52 coral arch & ID=54 pylons)
    if (uEnableActor != 0) {
      ivec2 lp = gp - uActorRoi.xy;
      if (lp.x >= 0 && lp.y >= 0 && lp.x < uActorRoi.z && lp.y < uActorRoi.w) {
        vec4 aRgba = texelFetch(uOceanActorRgba, lp, 0);
        if (aRgba.a > 0.0) {
          float statZ = decOceanDepth(texelFetch(uOceanStatRg16, gp, 0));
          vec4 zPx = texelFetch(uOceanActorRg16, lp, 0);
          float zAct = decOceanDepth(zPx);
          int idAct = decOceanId(zPx);
          bool actValid = (idAct > 0) && (zAct < 1e8);
          float zEff = zAct;
          if (!actValid) {
            float mn = 1e9;
            for (int dy = -1; dy <= 1; dy++) {
              int ny = lp.y + dy;
              if (ny < 0 || ny >= uActorRoi.w) continue;
              for (int dx = -1; dx <= 1; dx++) {
                int nx = lp.x + dx;
                if (nx < 0 || nx >= uActorRoi.z) continue;
                float nz = decOceanDepth(texelFetch(uOceanActorRg16, ivec2(nx, ny), 0));
                if (nz < mn) mn = nz;
              }
            }
            zEff = mn;
          }
          if (zEff <= statZ + uDepthEps) {
            col = col * (1.0 - aRgba.a) + srgbToLin(aRgba.rgb) * aRgba.a;
          }
        }
      }
    }

    fragColor = vec4(linToSrgb(col), 1.0);
  }`;

  window.createM7Engine = function createM7Engine(opts) {
    const IDX = window.__M3B_INDEX__ || window.__M3B_ASSET_INDEX__;
    const PACK_IDX = window.__M3B_PACK_C_INDEX__ || null;
    const E7_PACK_IDX = window.__M6B_PACK_E7_INDEX__ || null;
    const CFG = window.__M7_CONFIG__;
    const GATE = window.STARFIRE_E2_STATE_GATE || null;
    if (!IDX || !CFG) throw new Error("Missing __M3B_INDEX__ or __M7_CONFIG__");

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
      w4Base: new URL(params.get("w4Base") || CFG.upstreamPaths.w4Base, location.href).href,
      e7Role2Base: new URL(params.get("e7Role2Base") || CFG.upstreamPaths.e7Role2Base, location.href).href,
      e7PackBase: new URL(params.get("e7PackBase") || CFG.upstreamPaths.e7PackBase, location.href).href,
      l4Base: new URL(params.get("l4Base") || CFG.upstreamPaths.l4Base, location.href).href,
      e8L4Base: new URL(params.get("e8L4Base") || CFG.upstreamPaths.e8L4Base, location.href).href,
      g1OceanBase: new URL(params.get("g1OceanBase") || CFG.upstreamPaths.g1OceanBase, location.href).href,
    };

    const budgetMiB = Math.max(32, Math.min(256, Number(params.get("budgetMiB") || 76)));
    const lookaheadFrames = Math.max(1, Math.min(4, Number(params.get("la") || 2)));
    const prefetchEnabledParam = params.get("prefetch") !== "0";
    const forceNoGl = params.get("noWebGL") === "1";
    const initE7PackEnabled = params.get("e7Pack") !== "0";
    const initBatchReadEnabled = params.get("batchRead") !== "0";
    const hasImageDecoder = typeof window.ImageDecoder === "function";
    const initImgDecEnabled = hasImageDecoder && initBatchReadEnabled && params.get("imgDec") !== "0";

    const F_MIN = CFG.worldFrameMin;
    const F_MAX = CFG.worldFrameMax;
    const SH_MIN = CFG.shelterFrameRange[0];
    const SH_MAX = CFG.shelterFrameRange[1];
    const LANDING_F = CFG.landingFrame;
    const L4_CFG = CFG.l4Warehouse;
    const L4_MIN = L4_CFG.frameMin;
    const L4_MAX = L4_CFG.frameMax;
    const L4_STORE_F = L4_CFG.storeEventFrame;
    const L4_DEPTH_EPS = L4_CFG.depthEpsM;
    const E8_CFG = CFG.e8L4;
    const G1_CFG = CFG.g1Ocean;
    const G1_MIN = G1_CFG.frameMin;
    const G1_MAX = G1_CFG.frameMax;
    const G1_DOCK_F = G1_CFG.dockEventFrame;
    const G1_DEPTH_EPS = G1_CFG.depthEpsM;
    const G1_SHADOW_TINT = G1_CFG.shadowTintLin;
    const MAX_E7_PACK_BUFFERS = 4;

    // Canvas2D & pre-allocated single-atlas straight-alpha reader (eliminates per-image texImage2D realloc + multi-readPixels!)
    const ctx2d = canvas2d.getContext("2d", { willReadFrequently: true });
    const READER_ATLAS_W = 1408;
    const READER_ATLAS_H = 1024;
    const readerCanvas = document.createElement("canvas");
    readerCanvas.width = 2; readerCanvas.height = 2;
    let readerGl = null, readerTex = null, readerFbo = null, readerAtlasTex = null, readerAtlasFbo = null, readerAtlasBuf = null;
    try {
      readerGl = readerCanvas.getContext("webgl2", { premultipliedAlpha: false, preserveDrawingBuffer: false });
      if (readerGl) {
        readerTex = readerGl.createTexture();
        readerFbo = readerGl.createFramebuffer();
        readerAtlasTex = readerGl.createTexture();
        readerAtlasFbo = readerGl.createFramebuffer();
        readerGl.bindTexture(readerGl.TEXTURE_2D, readerAtlasTex);
        readerGl.texParameteri(readerGl.TEXTURE_2D, readerGl.TEXTURE_MIN_FILTER, readerGl.NEAREST);
        readerGl.texParameteri(readerGl.TEXTURE_2D, readerGl.TEXTURE_MAG_FILTER, readerGl.NEAREST);
        readerGl.texParameteri(readerGl.TEXTURE_2D, readerGl.TEXTURE_WRAP_S, readerGl.CLAMP_TO_EDGE);
        readerGl.texParameteri(readerGl.TEXTURE_2D, readerGl.TEXTURE_WRAP_T, readerGl.CLAMP_TO_EDGE);
        readerGl.texImage2D(readerGl.TEXTURE_2D, 0, readerGl.RGBA, READER_ATLAS_W, READER_ATLAS_H, 0, readerGl.RGBA, readerGl.UNSIGNED_BYTE, null);
        readerGl.bindFramebuffer(readerGl.FRAMEBUFFER, readerAtlasFbo);
        readerGl.framebufferTexture2D(readerGl.FRAMEBUFFER, readerGl.COLOR_ATTACHMENT0, readerGl.TEXTURE_2D, readerAtlasTex, 0);
        readerGl.bindFramebuffer(readerGl.FRAMEBUFFER, null);
        readerAtlasBuf = new Uint8ClampedArray(READER_ATLAS_W * READER_ATLAS_H * 4);
      }
    } catch (_) { readerGl = null; }
    const c2dScratch = document.createElement("canvas");
    const c2dScratchCtx = c2dScratch.getContext("2d", { willReadFrequently: true });
    const scratchLinBuf = new Float32Array(IMG_W * IMG_H * 3);
    const scratchImgData = ctx2d.createImageData(IMG_W, IMG_H);

    // WebGL2 compositor context + GPU hardware/software capability + strict <=16 sampler audit across ALL 5 passes!
    const gl = forceNoGl ? null : canvasGl.getContext("webgl2", {
      antialias: false, alpha: false, depth: false, stencil: false,
      premultipliedAlpha: false, preserveDrawingBuffer: true,
    });
    let glVao = null, dummyTex = null, scratchFbo = null;
    let packProg = null, packLocs = {};
    let staticProg = null, staticLocs = {};
    let dynProg = null, dynLocs = {};
    let l4Prog = null, l4Locs = {};
    let oceanProg = null, oceanLocs = {};
    const fencePx = new Uint8Array(4);

    const glInfo = {
      available: false,
      unmaskedVendor: "N/A",
      unmaskedRenderer: "N/A",
      isSoftwareRenderer: true,
      maxTextureUnits: 0,
      samplersPerPass: { pass0_packMasks: 0, pass1_staticWeather: 0, pass2_dynamicComposite: 0, pass3_l4WarehouseE8: 0, pass4_g1Ocean: 0 },
      maxSamplersUsedPerPass: 0,
      d3d11TextureRedlinePass: false,
      recommendedRenderer: "canvas2d",
      fallbackReason: null,
    };

    function countActiveSamplers(glCtx, prog) {
      const n = glCtx.getProgramParameter(prog, glCtx.ACTIVE_UNIFORMS);
      let cnt = 0;
      for (let i = 0; i < n; i++) {
        const info = glCtx.getActiveUniform(prog, i);
        if (info && info.type === glCtx.SAMPLER_2D) cnt += (info.size || 1);
      }
      return cnt;
    }

    const webgl2Available = (() => {
      if (!gl) { glInfo.fallbackReason = forceNoGl ? "forced_no_webgl2" : "context_unavailable"; return false; }
      const dbg = gl.getExtension("WEBGL_debug_renderer_info");
      glInfo.unmaskedVendor = dbg ? String(gl.getParameter(dbg.UNMASKED_VENDOR_WEBGL) || "unknown") : String(gl.getParameter(gl.VENDOR) || "unknown");
      glInfo.unmaskedRenderer = dbg ? String(gl.getParameter(dbg.UNMASKED_RENDERER_WEBGL) || "unknown") : String(gl.getParameter(gl.RENDERER) || "unknown");
      glInfo.maxTextureUnits = Number(gl.getParameter(gl.MAX_TEXTURE_IMAGE_UNITS) || 0);
      glInfo.isSoftwareRenderer = /swiftshader|llvmpipe|softpipe|microsoft basic render|mesa.*offscreen|software/i.test(glInfo.unmaskedRenderer + " " + glInfo.unmaskedVendor);
      glInfo.recommendedRenderer = glInfo.isSoftwareRenderer ? "canvas2d" : "webgl2";
      try {
        const buildProg = (fsSrc, uNames) => {
          const comp = (t, src) => {
            const s = gl.createShader(t); gl.shaderSource(s, src); gl.compileShader(s);
            if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s));
            return s;
          };
          const pr = gl.createProgram();
          gl.attachShader(pr, comp(gl.VERTEX_SHADER, VS_SRC));
          gl.attachShader(pr, comp(gl.FRAGMENT_SHADER, fsSrc));
          gl.linkProgram(pr);
          if (!gl.getProgramParameter(pr, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(pr));
          const locs = {};
          for (const u of uNames) locs[u] = gl.getUniformLocation(pr, u);
          return { pr, locs };
        };

        const p0 = buildProg(FS_PACK_MASKS, ["uDeckMask", "uShadowMask", "uWaterMask"]);
        packProg = p0.pr; packLocs = p0.locs;

        const p1 = buildProg(FS_STATIC_WEATHER, [
          "uPlate", "uWetStone", "uWetWood", "uW4Bridge", "uW4Waterline", "uW4Writable",
          "uWetStoneRoi", "uWetWoodRoi", "uW4Roi",
          "uEnableWet", "uWoodUseConstRgb", "uEnableW4", "uW4HalfRes", "uWoodConstRgb",
          "uRainWetness", "uDryTimeMin", "uW4Age", "uW4Maint",
          "uStoneP0", "uStoneP1", "uStoneP2", "uWoodP0", "uWoodP1", "uWoodP2",
          "uW4P0", "uW4P1", "uW4P2", "uW4GrimeTint", "uW4MossTint", "uW4CoolTint",
        ]);
        staticProg = p1.pr; staticLocs = p1.locs;

        const p2 = buildProg(FS_DYN_COMP, [
          "uBasePlate", "uStaticRg16", "uStaticMasks",
          "uDeckAlpha", "uRole2Shadow", "uWaterRgba",
          "uShipRgba", "uShipRg16", "uWorkerRgba", "uWorkerRg16", "uCrateRgba", "uCrateRg16", "uRole2Rgba", "uRole2Rg16",
          "uRes", "uDeckRoi", "uWaterRoi", "uShipRoi", "uWorkerRoi", "uCrateRoi", "uRole2Roi",
          "uCamKind", "uEnableBg", "uEnableDeck", "uEnableRole2Shadow", "uEnableWater", "uEnableShip", "uEnableWorker", "uEnableCrate", "uEnableRole2",
          "uDeckMode", "uNeighbor8", "uAaAlphaMin", "uDeckTint", "uShadowFloor",
        ]);
        dynProg = p2.pr; dynLocs = p2.locs;

        const p3 = buildProg(FS_L4_WAREHOUSE, [
          "uPlate", "uStatRg16", "uFloorRecv", "uFloorShadow", "uActorRgba", "uActorRg16", "uW5Mask",
          "uRes", "uShadowRoi", "uActorRoi", "uEnableBg", "uEnableShadow", "uEnableActor",
          "uEnableW5", "uW5EnableB", "uW5Loads", "uDepthStep", "uDepthEps",
        ]);
        l4Prog = p3.pr; l4Locs = p3.locs;

        const p4 = buildProg(FS_G1_OCEAN, [
          "uOceanPlate", "uOceanStatRg16", "uOceanShadow", "uOceanActorRgba", "uOceanActorRg16",
          "uRes", "uShadowRoi", "uActorRoi", "uEnableBg", "uEnableShadow", "uEnableActor",
          "uDepthStep", "uDepthEps", "uShadowTint",
        ]);
        oceanProg = p4.pr; oceanLocs = p4.locs;

        const s0 = countActiveSamplers(gl, packProg);
        const s1 = countActiveSamplers(gl, staticProg);
        const s2 = countActiveSamplers(gl, dynProg);
        const s3 = countActiveSamplers(gl, l4Prog);
        const s4 = countActiveSamplers(gl, oceanProg);
        glInfo.samplersPerPass = {
          pass0_packMasks: s0,
          pass1_staticWeather: s1,
          pass2_dynamicComposite: s2,
          pass3_l4WarehouseE8: s3,
          pass4_g1Ocean: s4,
        };
        glInfo.maxSamplersUsedPerPass = Math.max(s0, s1, s2, s3, s4);
        glInfo.d3d11TextureRedlinePass = glInfo.maxSamplersUsedPerPass <= 16 && glInfo.maxSamplersUsedPerPass <= glInfo.maxTextureUnits;
        if (!glInfo.d3d11TextureRedlinePass) {
          throw new Error(`Sampler redline exceeded: ${glInfo.maxSamplersUsedPerPass} > min(16, ${glInfo.maxTextureUnits})`);
        }

        glVao = gl.createVertexArray();
        scratchFbo = gl.createFramebuffer();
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
        glInfo.fallbackReason = String(e);
        packProg = staticProg = dynProg = l4Prog = oceanProg = null;
        return false;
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

    function resolveL3ToL4Seq(seqIdx) {
      const s = Math.max(0, Math.min(107, Number(seqIdx) | 0));
      if (s < 48) {
        return { seqIdx: s, camera: "Cam_E0_Work", worldFrame: 114 + s, l4Frame: 0 };
      }
      return { seqIdx: s, camera: "Cam_L4_Warehouse", worldFrame: 161, l4Frame: s - 48 };
    }

    function getCutCamera(cutId, f) {
      const cut = CFG.cuts[cutId] || CFG.cuts.B_tail_work;
      if (cut.isL4Sequence) {
        return resolveL3ToL4Seq(f).camera;
      }
      for (const seg of cut.segments) {
        if (f >= seg.start && f <= seg.end) return seg.camera;
      }
      return cut.segments[cut.segments.length - 1].camera;
    }

    const reqCut = CFG.cuts[params.get("cut")] ? params.get("cut") : "B_tail_work";
    const initSeqIdx = (() => {
      const qs = params.get("seq");
      if (qs !== null) {
        const n = Number(qs);
        if (Number.isInteger(n) && n >= 0 && n <= 107) return n;
      }
      return 0;
    })();
    let initFrame = (() => {
      const qf = params.get("frame");
      if (qf !== null) {
        const n = Number(qf);
        if (Number.isInteger(n) && n >= F_MIN && n <= F_MAX) return n;
      }
      return 60;
    })();
    let initL4Frame = (() => {
      const qf = params.get("l4Frame");
      if (qf !== null) {
        const n = Number(qf);
        if (Number.isInteger(n) && n >= L4_MIN && n <= L4_MAX) return n;
      }
      return 0;
    })();
    const reqCam = params.get("cam");
    let initCam;
    let initManualCam = !!reqCam;
    if (reqCam === "Cam_E0_Work" || reqCam === "Cam_M1_Lookback" || reqCam === "Cam_M4_Shelter" || reqCam === "Cam_L4_Warehouse") {
      initCam = reqCam;
    } else if (reqCut === "L3_to_L4") {
      const rSeq = resolveL3ToL4Seq(initSeqIdx);
      initCam = rSeq.camera;
      initFrame = rSeq.worldFrame;
      initL4Frame = rSeq.l4Frame;
      initManualCam = false;
    } else {
      initCam = getCutCamera(reqCut, initFrame);
    }
    if (initCam === "Cam_M4_Shelter" && (initFrame < SH_MIN || initFrame > SH_MAX)) {
      initCam = getCutCamera(reqCut === "L3_to_L4" ? "B_tail_work" : reqCut, initFrame);
      initManualCam = false;
    }

    const reqSched = (params.get("mode") || "D+").toUpperCase();
    const initScheduleMode = (reqSched === "C") ? "C" : "D+";
    const reqRend = (params.get("renderer") || "auto").toLowerCase();
    const initRenderer = (reqRend === "webgl2" && webgl2Available)
      ? "webgl2"
      : (reqRend === "canvas2d" ? "canvas2d" : (webgl2Available && !glInfo.isSoftwareRenderer ? "webgl2" : "canvas2d"));

    // Parse tier shortcut (?tier=L0|L1|L2|L3) or explicit weather/w4/role2 params
    const presetMap = new Map(CFG.weathering.presets.map((p) => [p.id, p]));
    const w4Presets = CFG.w4Facade.presets;
    const reqTier = params.get("tier") && CFG.tiers[params.get("tier")] ? CFG.tiers[params.get("tier")] : null;

    const reqWeather = params.get("weather") || (reqTier ? reqTier.weatherPreset : "S0_off");
    const initPresetObj = presetMap.get(reqWeather) || presetMap.get("S0_off");
    let initDryTime = params.has("dryMin") ? Math.max(0, Math.min(90, Number(params.get("dryMin")))) : initPresetObj.dry_time_min;
    let initWetEnabled = params.has("dryMin") ? true : !!initPresetObj.enabled;
    let initRainWet = params.has("dryMin") ? 1.0 : Number(initPresetObj.rain_wetness);

    const reqW4PresetId = params.get("w4") || (reqTier ? reqTier.w4Preset : "T0_Clean_Dry");
    const w4PresetObj = w4Presets[reqW4PresetId] || w4Presets.T0_Clean_Dry;
    let initW4Enabled = params.has("w4")
      ? (reqW4PresetId !== "0" && reqW4PresetId !== "off" && !!w4PresetObj.enabled)
      : (reqTier ? !!reqTier.w4Enabled : false);
    let initW4Age = params.has("age") ? Math.max(0, Math.min(1, Number(params.get("age")))) : Number(w4PresetObj.age || 0);
    let initW4Maint = params.has("maint") ? Math.max(0, Math.min(1, Number(params.get("maint")))) : Number(w4PresetObj.maintenance || 0);
    if (params.has("w4") && w4Presets[reqW4PresetId] && !params.has("weather") && !params.has("dryMin")) {
      initDryTime = Number(w4PresetObj.dry_time_min);
      initRainWet = Number(w4PresetObj.rain_wetness);
      if (w4PresetObj.ground_preset_sync && presetMap.has(w4PresetObj.ground_preset_sync)) {
        const gp = presetMap.get(w4PresetObj.ground_preset_sync);
        initWetEnabled = !!gp.enabled;
      }
    }
    if (params.has("age") && initW4Age > 0 && !params.has("w4")) initW4Enabled = true;

    const initRole2Enabled = params.has("role2")
      ? (params.get("role2") === "1" || params.get("role2") === "true" || params.get("role2") === "on")
      : (reqTier ? !!reqTier.role2Enabled : false);

    // M7: Dual-ecosystem boot (?eco=ocean|land) & E8-L4 close-up LOD / W5 bronze params
    const reqEco = (params.get("eco") || "land").toLowerCase();
    const initEcosystem = (reqEco === "ocean" || reqEco === "g1") ? "ocean" : "land";
    const initOceanFrame = (() => {
      const qf = params.get("oceanFrame") ?? params.get("g1Frame");
      if (qf !== null) {
        const n = Number(qf);
        if (Number.isInteger(n) && n >= G1_MIN && n <= G1_MAX) return n;
      }
      return 0;
    })();
    const reqL4Lod = (params.get("l4Lod") || params.get("lod") || "A").toUpperCase();
    const initL4LodTier = reqL4Lod === "B" ? "B" : "A";
    const reqE8PresetId = params.get("e8Preset") || "";
    const reqE8Preset = E8_CFG.presets[reqE8PresetId] || null;
    let initL4Bronze = reqE8Preset ? !!reqE8Preset.bronzeEnabled : (params.get("bronze") === "1");
    let initL4W5Enabled = reqE8Preset ? !!reqE8Preset.w5Enabled : (params.get("w5") === "1");
    let initL4W5EnableB = reqE8Preset ? !!reqE8Preset.enableB : (params.get("w5B") !== "0");
    let initL4W5Dust = reqE8Preset ? Number(reqE8Preset.dustLoad) : (initL4W5Enabled ? 0.72 : 0.0);
    let initL4W5Damp = reqE8Preset ? Number(reqE8Preset.dampLoad) : (initL4W5Enabled ? 0.72 : 0.0);
    let initL4W5Age = reqE8Preset ? Number(reqE8Preset.metalAge) : (initL4W5Enabled ? 0.94 : 0.0);
    let initL4W5Maint = params.has("w5Maint")
      ? Math.max(0, Math.min(0.75, Number(params.get("w5Maint"))))
      : (reqE8Preset ? Number(reqE8Preset.maintenance) : 0.0);
    if (initL4W5Enabled && !initL4Bronze) initL4Bronze = true;

    const state = {
      ecosystem: initEcosystem,
      cutId: reqCut,
      manualCamera: initManualCam,
      camera: initCam,
      scheduleMode: initScheduleMode,
      rendererPolicy: reqRend === "auto" ? "auto" : initRenderer,
      renderer: initRenderer,
      e7PackEnabled: initE7PackEnabled,
      batchReadEnabled: initBatchReadEnabled,
      imgDecEnabled: initImgDecEnabled,
      buildState: initGate.sampleId,
      gateAllowed: initGate.allowed,
      gateVerdict: initGate.verdict,
      gateReason: initGate.reason,
      worldFrame: initFrame,
      l4Frame: initL4Frame,
      l3ToL4SeqIdx: initSeqIdx,
      oceanFrame: initOceanFrame,
      lastDirection: 1,
      playing: false,
      shipmentCount: 0,
      shipmentArmed: true,
      warehouseStoredCount: 0,
      warehouseStoredArmed: true,
      oceanPodDockedCount: 0,
      oceanPodDockedArmed: true,
      lastL4Id43OccludedPx: 0,
      lastG1CoralArch52OccludedPx: 0,
      simDispatch: 0,
      // M7: E8-L4 close-up LOD & single-RGBA8 W5 Bronze B state
      l4LodTier: initL4LodTier,
      l4BronzeEnabled: initL4Bronze,
      l4W5Enabled: initL4W5Enabled,
      l4W5EnableB: initL4W5EnableB,
      l4W5Dust: initL4W5Dust,
      l4W5Damp: initL4W5Damp,
      l4W5Age: initL4W5Age,
      l4W5Maint: initL4W5Maint,
      l4W5Preset: reqE8Preset ? reqE8PresetId : (initL4W5Enabled ? "stateC_RGB" : (initL4Bronze ? "bronze_clean" : "clean")),
      // Unified W3b + W4 decoupled multi-timescale clocks (never reset on cut/pause/scrub/L4/eco-switch!)
      weatherPreset: params.has("dryMin") ? "custom" : initPresetObj.id,
      wetEnabled: initWetEnabled,
      rainWetness: initRainWet,
      dryTimeMin: initDryTime,
      m1SyncedMask: params.get("m1Sync") === "1",
      w4Enabled: initW4Enabled,
      w4Preset: w4Presets[reqW4PresetId] ? reqW4PresetId : (initW4Enabled ? "custom" : "T0_Clean_Dry"),
      w4Age: initW4Age,
      w4Maint: initW4Maint,
      // E7 Second Profession toggle
      role2Enabled: initRole2Enabled,
      layers: { bg: true, wetness: true, w4: true, shadow: true, water: true, ship: true, worker: true, crate: true, role2: true, l4Actor: true, oceanActor: true },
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
        gl.bindFramebuffer(gl.FRAMEBUFFER, null);
        gl.disable(gl.SCISSOR_TEST);
        gl.viewport(0, 0, IMG_W, IMG_H);
        gl.clearColor(0, 0, 0, 1);
        gl.clear(gl.COLOR_BUFFER_BIT);
      }
    }
    if (!state.gateAllowed) {
      clearBothCanvases();
      blockedBanner.style.display = "flex";
      blockedMeta.textContent = `sample=${state.buildState} | eco=${state.ecosystem} | verdict=${state.gateVerdict} | simDispatch=0 | zero_built_flash=true | prefetch=0`;
    }

    // =========================================================================
    // HONEST TELEMETRY (CPU + Staging + PackBuf + GPU VRAM + Land/L4/E8/Ocean)
    // =========================================================================
    const telemetry = {
      budgetMiB,
      lookaheadFrames,
      networkRequestsTotal: 0,
      networkRequestsPrefetch: 0,
      networkBytesTotal: 0,
      networkBytesForeground: 0,
      networkBytesPrefetch: 0,
      // M7 Dual-Ecosystem strict network isolation counters
      landNetworkRequests: 0,
      landNetworkBytes: 0,
      oceanNetworkRequests: 0,
      oceanNetworkBytes: 0,
      wetnessNetworkRequests: 0,
      wetnessNetworkBytes: 0,
      w4NetworkRequests: 0,
      w4NetworkBytes: 0,
      role2NetworkRequests: 0,
      role2NetworkBytes: 0,
      shelterNetworkRequests: 0,
      shelterNetworkBytes: 0,
      shelterResidentCpuBytes: 0,
      shelterResidentGpuBytes: 0,
      shelterResidentPeakBytes: 0,
      shelterReclaimedBytesTotal: 0,
      shelterBlockedOutOfRangeCount: 0,
      // L4 Warehouse + E8-L4 on-demand & reclamation counters
      l4NetworkRequests: 0,
      l4NetworkBytes: 0,
      e8NetworkRequests: 0,
      e8NetworkBytes: 0,
      l4ResidentCpuBytes: 0,
      l4ResidentGpuBytes: 0,
      l4ResidentPeakBytes: 0,
      l4ReclaimedBytesTotal: 0,
      // M7 Land vs Ocean resident & reclamation counters
      landResidentCpuBytes: 0,
      landResidentGpuBytes: 0,
      landResidentPeakBytes: 0,
      landReclaimedBytesTotal: 0,
      oceanResidentCpuBytes: 0,
      oceanResidentGpuBytes: 0,
      oceanResidentPeakBytes: 0,
      oceanReclaimedBytesTotal: 0,
      // M3b pack counters
      packFetchCount: 0,
      packUniqueCount: 0,
      packDuplicateFetchCount: 0,
      packDuplicateBytes: 0,
      inFlightPackCoalescedCount: 0,
      packFallbackCount: 0,
      packEvictionCount: 0,
      // M6b E7 pack counters
      e7PackFetchCount: 0,
      e7PackUniqueCount: 0,
      e7PackDuplicateFetchCount: 0,
      e7PackDuplicateBytes: 0,
      e7PackInFlightCoalescedCount: 0,
      e7PackFallbackCount: 0,
      e7PackEvictionCount: 0,
      e7PackBufferBytesCurrent: 0,
      e7PackBufferBytesPeak: 0,
      // ReaderGL readback & WebCodecs ImageDecoder counters (0 readPixels on native ImageDecoder!)
      readerGlReadPixelsCount: 0,
      readerGlBatchedReadPixelsCount: 0,
      readerGlBatchedItemsTotal: 0,
      imageDecoderCount: 0,
      // Memory watermarks
      cpuStaticBytesCurrent: 0,
      cpuDynamicBytesCurrent: 0,
      cpuWetnessBytesCurrent: 0,
      cpuW4BytesCurrent: 0,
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
      gpuW4BytesCurrent: 0,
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
      glPass1Rebuilds: 0,
      lastPhaseMs: {
        packFetchMs: 0, packUnpackMs: 0, decodeReadyMs: 0,
        compositeMs: 0, putImageMs: 0,
        glUploadMs: 0, glPass1Ms: 0, glDrawSubmitMs: 0, glFenceMs: 0,
        totalCommitMs: 0, fromLookaheadHit: false,
      },
      packFetchLog: [],
      e7PackFetchLog: [],
    };

    const seenPackIds = new Set();
    const packFetchCounts = new Map();
    const seenE7PackIds = new Set();
    const e7PackFetchCounts = new Map();

    // Land Caches
    const staticCpuCache = new Map();
    const dynCpuCache = new Map();
    const wetnessCpuCache = new Map();
    const w4CpuCache = new Map();        // cam -> { roi, rgbaFull, wlFull, bytes }
    const staticGpuCache = new Map();    // cam -> { cfg, plate, statRg16, staticMasksTex?, shipRgba?, shipRg16?, compKey, compTex, compBytes, bytes }
    const dynGpuCache = new Map();
    const wetnessGpuCache = new Map();
    const w4GpuCache = new Map();        // cam -> { roi, halfRes, bridgeTex, wlTex, writableTex?, bytes }

    // L4 Warehouse + E8-L4 dedicated caches (zero-allocated until Cam_L4_Warehouse is entered; reclaimed to 0 B on leave!)
    let l4StaticCpu = null;
    let l4StaticGpu = null;
    const l4DynCpuCache = new Map();     // l4Frame (0..59) -> { frame, shadow, actorA, actorB, bytes, lastUsedSeq }
    const l4DynGpuCache = new Map();     // l4Frame (0..59) -> { frame, shadow, actorARgba, actorARg16, actorBRgba, actorBRg16, bytes, lastUsedSeq }

    // M7 G1 Deep-Sea Ocean dedicated caches (strictly 0 B on Land; reclaimed to 0 B on ecosystem switch!)
    let oceanStaticCpu = null;
    let oceanStaticGpu = null;
    const oceanDynCpuCache = new Map();  // g1Frame (0..59) -> { frame, shadow, actor, bytes, lastUsedSeq }
    const oceanDynGpuCache = new Map();  // g1Frame (0..59) -> { frame, shadow, actorRgba, actorRg16, bytes, lastUsedSeq }

    const packBufferCache = new Map();
    const inFlightPacks = new Map();
    const failedPacks = new Set();
    const e7PackBufferCache = new Map();
    const inFlightE7Packs = new Map();
    const failedE7Packs = new Set();
    const inFlightFetches = new Map();
    const inFlightDecodes = new Map();
    const sharedEndPoseSlices = new Map();
    const asyncBitmapCache = new Map();

    let navEpoch = 1;
    let validStreamEpoch = 1;
    let lruSeq = 0;
    let injectedDelayRule = null;
    let dirtyCanvasKey = null;
    let prevDirtyRect = [0, 0, IMG_W, IMG_H];
    let prevLinRect = [0, 0, IMG_W, IMG_H];
    let prevDirtyRects = [[0, 0, IMG_W, IMG_H]];

    function isWetActive() {
      return !!(state.wetEnabled && state.layers.wetness && state.rainWetness > 1e-6 && state.dryTimeMin < 90.0);
    }
    function isW4ActiveForCam(cam) {
      if (cam === "Cam_M4_Shelter" || cam === "Cam_L4_Warehouse" || cam === "Cam_G1_OceanHarbor" || !CFG.w4Facade.cameras[cam]) return false;
      if (!state.w4Enabled || !state.layers.w4) return false;
      const rainOn = state.rainWetness > 1e-6 && state.dryTimeMin < 90.0;
      const ageOn = state.w4Age > 1e-6;
      return rainOn || ageOn;
    }
    function isRole2ActiveForCam(cam) {
      return !!(state.role2Enabled && state.layers.role2 && cam !== "Cam_M4_Shelter" && cam !== "Cam_L4_Warehouse" && cam !== "Cam_G1_OceanHarbor");
    }
    function isShelterAllowedAt(f) {
      return f >= SH_MIN && f <= SH_MAX;
    }
    function isL4W5Active() {
      if (!state.l4W5Enabled) return false;
      return (state.l4W5Dust > 1e-6) || (state.l4W5Damp > 1e-6) || (state.l4W5Age > 1e-6 && state.l4W5EnableB);
    }
    function l4W5StateKey() {
      const bKey = state.l4BronzeEnabled ? "br1" : "br0";
      if (!isL4W5Active()) return `${bKey}|w5off`;
      return `${bKey}|w5:${state.l4W5Dust.toFixed(3)}:${state.l4W5Damp.toFixed(3)}:${state.l4W5Age.toFixed(3)}:${state.l4W5Maint.toFixed(3)}:${state.l4W5EnableB ? 1 : 0}`;
    }
    function weatherCacheKey(cam) {
      if (!isWetActive()) return "dry";
      return `wet:${state.rainWetness.toFixed(4)}:${state.dryTimeMin.toFixed(3)}:${cam === "Cam_M1_Lookback" ? (state.m1SyncedMask ? "sync" : "w3") : "std"}`;
    }
    function w4CacheKey(cam) {
      if (!isW4ActiveForCam(cam)) return "w4off";
      return `w4:${state.rainWetness.toFixed(4)}:${state.dryTimeMin.toFixed(3)}:${state.w4Age.toFixed(4)}:${state.w4Maint.toFixed(4)}`;
    }
    function staticCompositeKey(cam) {
      return `${weatherCacheKey(cam)}|${w4CacheKey(cam)}`;
    }

    function updateMemoryTelemetry() {
      let cSt = 0, cDyn = 0, cWet = 0, cW4 = 0, shCpu = 0, l4Cpu = 0, ocCpu = 0;
      for (const [cam, v] of staticCpuCache.entries()) {
        const b = v.bytes + (v.compBytes || 0);
        cSt += b;
        if (cam === "Cam_M4_Shelter") shCpu += b;
      }
      if (l4StaticCpu) { cSt += l4StaticCpu.bytes; l4Cpu += l4StaticCpu.bytes; }
      if (oceanStaticCpu) { cSt += oceanStaticCpu.bytes; ocCpu += oceanStaticCpu.bytes; }
      for (const v of dynCpuCache.values()) {
        cDyn += v.bytes;
        if (v.cam === "Cam_M4_Shelter") shCpu += v.bytes;
      }
      for (const v of l4DynCpuCache.values()) {
        cDyn += v.bytes;
        l4Cpu += v.bytes;
      }
      for (const v of oceanDynCpuCache.values()) {
        cDyn += v.bytes;
        ocCpu += v.bytes;
      }
      for (const v of wetnessCpuCache.values()) {
        cWet += v.bytes;
        if (v.cam === "Cam_M4_Shelter") shCpu += v.bytes;
      }
      for (const v of w4CpuCache.values()) cW4 += v.bytes;

      let staging = 0;
      for (const v of asyncBitmapCache.values()) {
        if (!v.cancelled) {
          staging += v.bytes;
          if (v.cam === "Cam_L4_Warehouse") l4Cpu += v.bytes;
          else if (v.cam === "Cam_G1_OceanHarbor") ocCpu += v.bytes;
        }
      }
      let pBuf = 0, e7PBuf = 0;
      for (const v of packBufferCache.values()) pBuf += v.bytes;
      for (const v of e7PackBufferCache.values()) { e7PBuf += v.bytes; pBuf += v.bytes; }
      for (const v of sharedEndPoseSlices.values()) pBuf += v.byteLength;

      let gSt = 0, gDyn = 0, gWet = 0, gW4 = 0, shGpu = 0, l4Gpu = 0, ocGpu = 0;
      for (const [cam, v] of staticGpuCache.entries()) {
        const b = v.bytes + (v.compBytes || 0);
        gSt += b;
        if (cam === "Cam_M4_Shelter") shGpu += b;
      }
      if (l4StaticGpu) { gSt += l4StaticGpu.bytes; l4Gpu += l4StaticGpu.bytes; }
      if (oceanStaticGpu) { gSt += oceanStaticGpu.bytes; ocGpu += oceanStaticGpu.bytes; }
      for (const v of dynGpuCache.values()) {
        gDyn += v.bytes;
        if (v.cam === "Cam_M4_Shelter") shGpu += v.bytes;
      }
      for (const v of l4DynGpuCache.values()) {
        gDyn += v.bytes;
        l4Gpu += v.bytes;
      }
      for (const v of oceanDynGpuCache.values()) {
        gDyn += v.bytes;
        ocGpu += v.bytes;
      }
      for (const v of wetnessGpuCache.values()) {
        gWet += v.bytes;
        if (v.cam === "Cam_M4_Shelter") shGpu += v.bytes;
      }
      for (const v of w4GpuCache.values()) gW4 += v.bytes;

      telemetry.cpuStaticBytesCurrent = cSt;
      telemetry.cpuDynamicBytesCurrent = cDyn;
      telemetry.cpuWetnessBytesCurrent = cWet;
      telemetry.cpuW4BytesCurrent = cW4;
      telemetry.cpuDecodedBytesCurrent = cSt + cDyn + cWet + cW4;
      if (telemetry.cpuDecodedBytesCurrent > telemetry.cpuDecodedBytesPeak) telemetry.cpuDecodedBytesPeak = telemetry.cpuDecodedBytesCurrent;

      telemetry.inFlightStagingBytesCurrent = staging;
      if (staging > telemetry.inFlightStagingBytesPeak) telemetry.inFlightStagingBytesPeak = staging;

      telemetry.e7PackBufferBytesCurrent = e7PBuf;
      if (e7PBuf > telemetry.e7PackBufferBytesPeak) telemetry.e7PackBufferBytesPeak = e7PBuf;

      telemetry.packBufferBytesCurrent = pBuf;
      if (pBuf > telemetry.packBufferBytesPeak) telemetry.packBufferBytesPeak = pBuf;

      const simCpu = telemetry.cpuDecodedBytesCurrent + staging + pBuf;
      telemetry.simultaneousCpuMemoryBytesCurrent = simCpu;
      if (simCpu > telemetry.simultaneousCpuMemoryBytesPeak) telemetry.simultaneousCpuMemoryBytesPeak = simCpu;

      telemetry.gpuStaticBytesCurrent = gSt;
      telemetry.gpuDynamicBytesCurrent = gDyn;
      telemetry.gpuWetnessBytesCurrent = gWet;
      telemetry.gpuW4BytesCurrent = gW4;
      const gTot = gSt + gDyn + gWet + gW4;
      telemetry.gpuTextureBytesCurrent = gTot;
      if (gTot > telemetry.gpuTextureBytesPeak) telemetry.gpuTextureBytesPeak = gTot;

      const simTot = simCpu + gTot;
      telemetry.simultaneousTotalMemoryBytesCurrent = simTot;
      if (simTot > telemetry.simultaneousTotalMemoryBytesPeak) telemetry.simultaneousTotalMemoryBytesPeak = simTot;

      telemetry.shelterResidentCpuBytes = shCpu;
      telemetry.shelterResidentGpuBytes = shGpu;
      if (shCpu + shGpu > telemetry.shelterResidentPeakBytes) telemetry.shelterResidentPeakBytes = shCpu + shGpu;

      telemetry.l4ResidentCpuBytes = l4Cpu;
      telemetry.l4ResidentGpuBytes = l4Gpu;
      if (l4Cpu + l4Gpu > telemetry.l4ResidentPeakBytes) telemetry.l4ResidentPeakBytes = l4Cpu + l4Gpu;

      const landCpu = simCpu - ocCpu;
      const landGpu = gTot - ocGpu;
      telemetry.landResidentCpuBytes = landCpu;
      telemetry.landResidentGpuBytes = landGpu;
      if (landCpu + landGpu > telemetry.landResidentPeakBytes) telemetry.landResidentPeakBytes = landCpu + landGpu;

      telemetry.oceanResidentCpuBytes = ocCpu;
      telemetry.oceanResidentGpuBytes = ocGpu;
      if (ocCpu + ocGpu > telemetry.oceanResidentPeakBytes) telemetry.oceanResidentPeakBytes = ocCpu + ocGpu;
    }

    // =========================================================================
    // BITMAP PIXEL EXTRACTION (Pre-allocated Single-Atlas Batched Readback!) & GPU UPLOAD
    // =========================================================================
    function extractPixelsFromBitmap(bm, needStraightAlpha) {
      const w = bm.width, h = bm.height;
      if (needStraightAlpha && readerGl) {
        readerGl.pixelStorei(readerGl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, false);
        readerGl.pixelStorei(readerGl.UNPACK_COLORSPACE_CONVERSION_WEBGL, readerGl.NONE);
        readerGl.pixelStorei(readerGl.UNPACK_FLIP_Y_WEBGL, false);
        const out = new Uint8ClampedArray(w * h * 4);
        if (state.batchReadEnabled && readerAtlasTex && w <= READER_ATLAS_W && h <= READER_ATLAS_H) {
          readerGl.bindTexture(readerGl.TEXTURE_2D, readerAtlasTex);
          readerGl.texSubImage2D(readerGl.TEXTURE_2D, 0, 0, 0, readerGl.RGBA, readerGl.UNSIGNED_BYTE, bm);
          readerGl.bindFramebuffer(readerGl.FRAMEBUFFER, readerAtlasFbo);
          readerGl.readPixels(0, 0, w, h, readerGl.RGBA, readerGl.UNSIGNED_BYTE, out);
          readerGl.bindFramebuffer(readerGl.FRAMEBUFFER, null);
        } else {
          readerGl.bindTexture(readerGl.TEXTURE_2D, readerTex);
          readerGl.texParameteri(readerGl.TEXTURE_2D, readerGl.TEXTURE_MIN_FILTER, readerGl.NEAREST);
          readerGl.texParameteri(readerGl.TEXTURE_2D, readerGl.TEXTURE_MAG_FILTER, readerGl.NEAREST);
          readerGl.texImage2D(readerGl.TEXTURE_2D, 0, readerGl.RGBA, readerGl.RGBA, readerGl.UNSIGNED_BYTE, bm);
          readerGl.bindFramebuffer(readerGl.FRAMEBUFFER, readerFbo);
          readerGl.framebufferTexture2D(readerGl.FRAMEBUFFER, readerGl.COLOR_ATTACHMENT0, readerGl.TEXTURE_2D, readerTex, 0);
          readerGl.readPixels(0, 0, w, h, readerGl.RGBA, readerGl.UNSIGNED_BYTE, out);
          readerGl.bindFramebuffer(readerGl.FRAMEBUFFER, null);
        }
        telemetry.readerGlReadPixelsCount += 1;
        return { w, h, data: out };
      }
      if (c2dScratch.width !== w || c2dScratch.height !== h) { c2dScratch.width = w; c2dScratch.height = h; }
      c2dScratchCtx.clearRect(0, 0, w, h);
      c2dScratchCtx.drawImage(bm, 0, 0);
      return { w, h, data: c2dScratchCtx.getImageData(0, 0, w, h).data };
    }

    // Batches N straight-alpha ImageBitmaps into pre-allocated 1408x1024 readerAtlasTex via texSubImage2D
    // and executes ONE single gl.readPixels() per shelf batch -> 0 LSB bit-exact, ~9.5x faster than N separate readPixels!
    function batchExtractStraightRgba(items) {
      const outMap = new Map();
      if (!items || items.length === 0) return outMap;
      if (!state.batchReadEnabled || !readerGl || !readerAtlasTex || items.length === 1) {
        for (let i = 0; i < items.length; i++) {
          const it = items[i];
          outMap.set(it.key, extractPixelsFromBitmap(it.bm, true));
        }
        return outMap;
      }

      const flushBatch = (placements, maxX, usedH) => {
        if (!placements.length || maxX <= 0 || usedH <= 0) return;
        readerGl.bindFramebuffer(readerGl.FRAMEBUFFER, readerAtlasFbo);
        readerGl.readPixels(0, 0, maxX, usedH, readerGl.RGBA, readerGl.UNSIGNED_BYTE, readerAtlasBuf);
        readerGl.bindFramebuffer(readerGl.FRAMEBUFFER, null);
        telemetry.readerGlReadPixelsCount += 1;
        telemetry.readerGlBatchedReadPixelsCount += 1;
        telemetry.readerGlBatchedItemsTotal += placements.length;
        const srcStride = maxX * 4;
        for (let p = 0; p < placements.length; p++) {
          const pl = placements[p];
          const w = pl.w, h = pl.h, px = pl.x, py = pl.y;
          const dst = new Uint8ClampedArray(w * h * 4);
          const rowBytes = w * 4;
          const xOff = px * 4;
          for (let r = 0; r < h; r++) {
            const s0 = (py + r) * srcStride + xOff;
            dst.set(readerAtlasBuf.subarray(s0, s0 + rowBytes), r * rowBytes);
          }
          outMap.set(pl.key, { w, h, data: dst });
        }
      };

      readerGl.pixelStorei(readerGl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, false);
      readerGl.pixelStorei(readerGl.UNPACK_COLORSPACE_CONVERSION_WEBGL, readerGl.NONE);
      readerGl.pixelStorei(readerGl.UNPACK_FLIP_Y_WEBGL, false);
      readerGl.bindTexture(readerGl.TEXTURE_2D, readerAtlasTex);

      let placements = [];
      let curX = 0, curY = 0, rowH = 0, maxX = 0;
      for (let i = 0; i < items.length; i++) {
        const it = items[i];
        const w = it.bm.width, h = it.bm.height;
        if (w > READER_ATLAS_W || h > READER_ATLAS_H) {
          flushBatch(placements, maxX, curY + rowH);
          placements = []; curX = 0; curY = 0; rowH = 0; maxX = 0;
          outMap.set(it.key, extractPixelsFromBitmap(it.bm, true));
          readerGl.bindTexture(readerGl.TEXTURE_2D, readerAtlasTex);
          continue;
        }
        if (curX + w > READER_ATLAS_W) {
          curX = 0;
          curY += rowH;
          rowH = 0;
        }
        if (curY + h > READER_ATLAS_H) {
          flushBatch(placements, maxX, curY + rowH);
          placements = []; curX = 0; curY = 0; rowH = 0; maxX = 0;
          readerGl.bindTexture(readerGl.TEXTURE_2D, readerAtlasTex);
        }
        readerGl.texSubImage2D(readerGl.TEXTURE_2D, 0, curX, curY, readerGl.RGBA, readerGl.UNSIGNED_BYTE, it.bm);
        placements.push({ key: it.key, x: curX, y: curY, w, h });
        curX += w;
        if (curX > maxX) maxX = curX;
        if (h > rowH) rowH = h;
      }
      flushBatch(placements, maxX, curY + rowH);
      return outMap;
    }

    function uploadBitmapToGlTex(bm, frameStats, linearFilter) {
      const t0 = performance.now();
      const tex = gl.createTexture();
      gl.bindTexture(gl.TEXTURE_2D, tex);
      gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, false);
      gl.pixelStorei(gl.UNPACK_COLORSPACE_CONVERSION_WEBGL, gl.NONE);
      gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, false);
      const filt = linearFilter ? gl.LINEAR : gl.NEAREST;
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, filt);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, filt);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA8, gl.RGBA, gl.UNSIGNED_BYTE, bm);
      const dt = performance.now() - t0;
      if (frameStats) frameStats.glUploadMs += dt;
      telemetry.glUploadCount += 1;
      return { tex, w: bm.width, h: bm.height, bytes: bm.width * bm.height * 4 };
    }

    function allocGlRgba8Tex(w, h) {
      const tex = gl.createTexture();
      gl.bindTexture(gl.TEXTURE_2D, tex);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.NEAREST);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.NEAREST);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA8, w, h, 0, gl.RGBA, gl.UNSIGNED_BYTE, null);
      return { tex, w, h, bytes: w * h * 4 };
    }

    // =========================================================================
    // M3PK PACK PARSER, COALESCING & DIRECT FETCH (ON-DEMAND W3b/W4/ROLE2/SHELTER/L4/E8/G1)
    // =========================================================================
    function parseM3Pack(buf) {
      const dv = new DataView(buf);
      if (buf.byteLength < 8 || dv.getUint8(0) !== 0x4d || dv.getUint8(1) !== 0x33 || dv.getUint8(2) !== 0x50 || dv.getUint8(3) !== 0x4b) {
        throw new Error("Bad M3PK magic");
      }
      const hdrLen = dv.getUint32(4, true);
      const hdr = JSON.parse(new TextDecoder().decode(new Uint8Array(buf, 8, hdrLen)));
      const payload = new Uint8Array(buf, 8 + hdrLen);
      const entries = new Map();
      for (const e of hdr.entries || []) entries.set(e.rel, [e.offset, e.bytes]);
      return { u8: payload, entries, bytes: buf.byteLength };
    }

    // M7 Goal 1: MAX_PACK_BUFFERS = 4 + undecoded static-pack protection -> strictly 0 M3 duplicate pack refetches!
    function isStaticPackStillUndecoded(packId) {
      if (!packId.endsWith("_static_shared")) return false;
      const cam = packId.startsWith("work") ? "Cam_E0_Work" : (packId.startsWith("lookback") ? "Cam_M1_Lookback" : null);
      if (!cam) return false;
      return state.renderer === "webgl2" ? !staticGpuCache.has(cam) : !staticCpuCache.has(cam);
    }

    function evictPackBuffersIfNeeded(keepPackId) {
      while (packBufferCache.size > MAX_PACK_BUFFERS) {
        let oldestK = null, oldestSeq = Infinity;
        for (const [k, v] of packBufferCache.entries()) {
          if (k === keepPackId || isStaticPackStillUndecoded(k)) continue;
          if (v.lastUsedSeq < oldestSeq) { oldestSeq = v.lastUsedSeq; oldestK = k; }
        }
        if (!oldestK) {
          for (const [k, v] of packBufferCache.entries()) {
            if (k === keepPackId) continue;
            if (v.lastUsedSeq < oldestSeq) { oldestSeq = v.lastUsedSeq; oldestK = k; }
          }
        }
        if (!oldestK) break;
        packBufferCache.delete(oldestK);
        telemetry.packEvictionCount += 1;
      }
      updateMemoryTelemetry();
    }

    async function fetchPack(packId, isPrefetch, frameStats) {
      if (failedPacks.has(packId)) throw new Error("Pack marked failed: " + packId);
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
      if (!meta) { failedPacks.add(packId); throw new Error("Unknown pack: " + packId); }
      const p = (async () => {
        const t0 = performance.now();
        try {
          const resp = await fetch(bases.m3bPackBase + meta.file);
          if (!resp.ok) {
            failedPacks.add(packId);
            throw new Error(`HTTP ${resp.status} for ${packId}`);
          }
          const buf = await resp.arrayBuffer();
          const tNet = performance.now();
          const parsed = parseM3Pack(buf);
          const tUnp = performance.now();
          if (frameStats) { frameStats.packFetchMs += (tNet - t0); frameStats.packUnpackMs += (tUnp - tNet); }

          telemetry.networkRequestsTotal += 1;
          telemetry.networkBytesTotal += buf.byteLength;
          telemetry.landNetworkRequests += 1;
          telemetry.landNetworkBytes += buf.byteLength;
          if (isPrefetch) { telemetry.networkRequestsPrefetch += 1; telemetry.networkBytesPrefetch += buf.byteLength; }
          else { telemetry.networkBytesForeground += buf.byteLength; }

          telemetry.packFetchCount += 1;
          const prevCnt = packFetchCounts.get(packId) || 0;
          packFetchCounts.set(packId, prevCnt + 1);
          if (prevCnt > 0) {
            telemetry.packDuplicateFetchCount += 1;
            telemetry.packDuplicateBytes += buf.byteLength;
          } else {
            seenPackIds.add(packId);
            telemetry.packUniqueCount = seenPackIds.size;
          }
          telemetry.packFetchLog.push({ packId, bytes: buf.byteLength, isPrefetch, dup: prevCnt > 0 });

          // Retain the 8 compact terminal static slices from *_static_shared packs (Mode D+ 0 duplicate packs!)
          if (state.scheduleMode !== "C" && packId.endsWith("_static_shared")) {
            for (const [rel, [off, len]] of parsed.entries.entries()) {
              if (!rel.includes("_static/")) {
                if (!sharedEndPoseSlices.has(rel)) {
                  sharedEndPoseSlices.set(rel, parsed.u8.slice(off, off + len));
                }
              }
            }
          }

          const entry = { ...parsed, lastUsedSeq: ++lruSeq };
          packBufferCache.set(packId, entry);
          evictPackBuffersIfNeeded(packId);
          updateMemoryTelemetry();
          return entry;
        } finally {
          inFlightPacks.delete(packId);
        }
      })();
      inFlightPacks.set(packId, p);
      return p;
    }

    function evictE7PackBuffersIfNeeded(keepPackId) {
      while (e7PackBufferCache.size > MAX_E7_PACK_BUFFERS) {
        let oldestK = null, oldestSeq = Infinity;
        for (const [k, v] of e7PackBufferCache.entries()) {
          if (k === keepPackId) continue;
          if (v.lastUsedSeq < oldestSeq) { oldestSeq = v.lastUsedSeq; oldestK = k; }
        }
        if (!oldestK) break;
        e7PackBufferCache.delete(oldestK);
        telemetry.e7PackEvictionCount += 1;
      }
      updateMemoryTelemetry();
    }

    async function fetchE7Pack(packId, isPrefetch, frameStats) {
      if (failedE7Packs.has(packId)) throw new Error("E7 pack marked failed: " + packId);
      if (e7PackBufferCache.has(packId)) {
        const hit = e7PackBufferCache.get(packId);
        hit.lastUsedSeq = ++lruSeq;
        return hit;
      }
      if (inFlightE7Packs.has(packId)) {
        telemetry.e7PackInFlightCoalescedCount += 1;
        return inFlightE7Packs.get(packId);
      }
      const meta = E7_PACK_IDX && E7_PACK_IDX.packs && E7_PACK_IDX.packs[packId];
      if (!meta) { failedE7Packs.add(packId); throw new Error("Unknown E7 pack: " + packId); }
      const p = (async () => {
        const t0 = performance.now();
        try {
          const resp = await fetch(bases.e7PackBase + meta.file);
          if (!resp.ok) {
            failedE7Packs.add(packId);
            throw new Error(`HTTP ${resp.status} for E7 pack ${packId}`);
          }
          const buf = await resp.arrayBuffer();
          const tNet = performance.now();
          const parsed = parseM3Pack(buf);
          const tUnp = performance.now();
          if (frameStats) { frameStats.packFetchMs += (tNet - t0); frameStats.packUnpackMs += (tUnp - tNet); }

          telemetry.networkRequestsTotal += 1;
          telemetry.networkBytesTotal += buf.byteLength;
          telemetry.landNetworkRequests += 1;
          telemetry.landNetworkBytes += buf.byteLength;
          telemetry.role2NetworkRequests += 1;
          telemetry.role2NetworkBytes += buf.byteLength;
          if (isPrefetch) { telemetry.networkRequestsPrefetch += 1; telemetry.networkBytesPrefetch += buf.byteLength; }
          else { telemetry.networkBytesForeground += buf.byteLength; }

          telemetry.e7PackFetchCount += 1;
          const prevCnt = e7PackFetchCounts.get(packId) || 0;
          e7PackFetchCounts.set(packId, prevCnt + 1);
          if (prevCnt > 0) {
            telemetry.e7PackDuplicateFetchCount += 1;
            telemetry.e7PackDuplicateBytes += buf.byteLength;
          } else {
            seenE7PackIds.add(packId);
            telemetry.e7PackUniqueCount = seenE7PackIds.size;
          }
          telemetry.e7PackFetchLog.push({ packId, bytes: buf.byteLength, isPrefetch, dup: prevCnt > 0 });

          const entry = { ...parsed, lastUsedSeq: ++lruSeq };
          e7PackBufferCache.set(packId, entry);
          evictE7PackBuffersIfNeeded(packId);
          updateMemoryTelemetry();
          return entry;
        } finally {
          inFlightE7Packs.delete(packId);
        }
      })();
      inFlightE7Packs.set(packId, p);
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
          if (category === "ocean") {
            telemetry.oceanNetworkRequests += 1;
            telemetry.oceanNetworkBytes += buf.byteLength;
          } else {
            telemetry.landNetworkRequests += 1;
            telemetry.landNetworkBytes += buf.byteLength;
            if (category === "shelter") {
              telemetry.shelterNetworkRequests += 1;
              telemetry.shelterNetworkBytes += buf.byteLength;
            } else if (category === "wetness") {
              telemetry.wetnessNetworkRequests += 1;
              telemetry.wetnessNetworkBytes += buf.byteLength;
            } else if (category === "w4") {
              telemetry.w4NetworkRequests += 1;
              telemetry.w4NetworkBytes += buf.byteLength;
            } else if (category === "role2") {
              telemetry.role2NetworkRequests += 1;
              telemetry.role2NetworkBytes += buf.byteLength;
            } else if (category === "l4") {
              telemetry.l4NetworkRequests += 1;
              telemetry.l4NetworkBytes += buf.byteLength;
            } else if (category === "e8") {
              telemetry.l4NetworkRequests += 1;
              telemetry.l4NetworkBytes += buf.byteLength;
              telemetry.e8NetworkRequests += 1;
              telemetry.e8NetworkBytes += buf.byteLength;
            }
          }
          return { u8: new Uint8Array(buf), blob: null, bytes: buf.byteLength };
        } finally {
          inFlightFetches.delete(url);
        }
      })();
      inFlightFetches.set(url, p);
      return p;
    }

    function toPngBlob(res) {
      if (!res.blob) res.blob = new Blob([res.u8], { type: "image/png" });
      return res.blob;
    }

    async function fetchM3AssetBlob(rel, isPrefetch, frameStats) {
      if (state.scheduleMode !== "C" && sharedEndPoseSlices.has(rel)) {
        const sl = sharedEndPoseSlices.get(rel);
        return { u8: sl, blob: null, bytes: sl.byteLength };
      }
      const relMap = PACK_IDX ? (PACK_IDX.rel_to_pack || PACK_IDX.relToPack) : null;
      const packId = relMap ? relMap[rel] : null;
      if (packId && !failedPacks.has(packId)) {
        try {
          const pk = await fetchPack(packId, isPrefetch, frameStats);
          const span = pk.entries.get(rel);
          if (span) return { u8: pk.u8.subarray(span[0], span[0] + span[1]), blob: null, bytes: span[1] };
        } catch (_) {
          telemetry.packFallbackCount += 1;
        }
      }
      return fetchDirectUrlBlob(bases.m3RuntimeBase + rel, "m3_loose", isPrefetch);
    }

    async function fetchE7AssetBlob(rel, isPrefetch, frameStats) {
      if (state.e7PackEnabled && E7_PACK_IDX) {
        const relMap = E7_PACK_IDX.rel_to_pack || E7_PACK_IDX.relToPack;
        const packId = relMap ? relMap[rel] : null;
        if (packId) {
          if (!failedE7Packs.has(packId)) {
            try {
              const pk = await fetchE7Pack(packId, isPrefetch, frameStats);
              const span = pk.entries.get(rel);
              if (span) return { u8: pk.u8.subarray(span[0], span[0] + span[1]), blob: null, bytes: span[1] };
            } catch (_) {
              telemetry.e7PackFallbackCount += 1;
            }
          } else {
            telemetry.e7PackFallbackCount += 1;
          }
        }
      }
      return fetchDirectUrlBlob(bases.e7Role2Base + rel, "role2", isPrefetch);
    }

    function swapBgraToRgbaInPlace(raw, force255) {
      if (IS_LITTLE_ENDIAN && (raw.byteOffset & 3) === 0 && (raw.byteLength & 3) === 0) {
        const u32 = new Uint32Array(raw.buffer, raw.byteOffset, raw.byteLength >>> 2);
        const n = u32.length;
        if (force255) {
          for (let i = 0; i < n; i++) {
            const v = u32[i];
            u32[i] = 0xff000000 | (v & 0x0000ff00) | ((v & 0xff) << 16) | ((v >>> 16) & 0xff);
          }
        } else {
          for (let i = 0; i < n; i++) {
            const v = u32[i];
            u32[i] = (v & 0xff00ff00) | ((v & 0xff) << 16) | ((v >>> 16) & 0xff);
          }
        }
      } else {
        for (let i = 0; i < raw.length; i += 4) {
          const tmp = raw[i];
          raw[i] = raw[i + 2];
          raw[i + 2] = tmp;
          if (force255) raw[i + 3] = 255;
        }
      }
    }

    // Native WebCodecs ImageDecoder: decodes straight-alpha & opaque PNG bytes asynchronously off-main-thread
    // directly into Uint8ClampedArray (0 LSB exact across RGBA/BGRA/BGRX/L8, ZERO readerGl.readPixels!).
    // When keepBgr=true (for RG16 depth & L8 grayscale masks), skips BGRA->RGBA swap completely!
    async function decodePngBytesViaImageDecoder(u8, needStraightAlpha, keepBgr) {
      const dec = new window.ImageDecoder({
        data: u8,
        type: "image/png",
        premultiplyAlpha: needStraightAlpha ? "none" : "default",
        colorSpaceConversion: "none",
      });
      try {
        const { image } = await dec.decode();
        try {
          const fmt = image.format;
          const w = image.codedWidth, h = image.codedHeight;
          const raw = new Uint8ClampedArray(image.allocationSize());
          const layout = await image.copyTo(raw);
          const stride = layout[0].stride;
          let data, isBgr = false, force255Pending = false;
          if (stride === w * 4 && (fmt === "RGBA" || fmt === "RGBX")) {
            data = raw;
            if (fmt === "RGBX" && !keepBgr) {
              for (let i = 3; i < data.length; i += 4) data[i] = 255;
            }
          } else if (stride === w * 4 && (fmt === "BGRA" || fmt === "BGRX")) {
            if (keepBgr) {
              data = raw;
              isBgr = true;
              force255Pending = fmt === "BGRX";
            } else {
              swapBgraToRgbaInPlace(raw, fmt === "BGRX");
              data = raw;
            }
          } else {
            data = new Uint8ClampedArray(w * h * 4);
            const fmtBgr = fmt === "BGRA" || fmt === "BGRX";
            const force255 = fmt === "BGRX" || fmt === "RGBX";
            for (let y = 0; y < h; y++) {
              const sRow = y * stride, dRow = y * w * 4;
              for (let x = 0; x < w; x++) {
                const s = sRow + x * 4, d = dRow + x * 4;
                if (fmtBgr) { data[d] = raw[s + 2]; data[d + 1] = raw[s + 1]; data[d + 2] = raw[s]; }
                else { data[d] = raw[s]; data[d + 1] = raw[s + 1]; data[d + 2] = raw[s + 2]; }
                data[d + 3] = force255 ? 255 : raw[s + 3];
              }
            }
          }
          telemetry.imageDecoderCount += 1;
          return { w, h, data, isBgr, force255Pending };
        } finally {
          image.close();
        }
      } finally {
        dec.close();
      }
    }

    // =========================================================================
    // ASYNC IMAGEBITMAP / RAW-PIXEL LOOKAHEAD & EPOCH CANCELLATION
    // =========================================================================
    function startBitmapLookahead(assetSpec, needStraightAlpha, cam, frame, epoch, keepBgr) {
      const bk = assetSpec.key;
      if (asyncBitmapCache.has(bk)) return;
      const wantRaw = state.renderer === "canvas2d" && state.imgDecEnabled;
      const ent = { promise: null, bm: null, raw: null, isRaw: wantRaw, bytes: 0, cam, frame, epoch, cancelled: false };
      ent.promise = (async () => {
        try {
          const res = assetSpec.kind === "m3"
            ? await fetchM3AssetBlob(assetSpec.rel, true, null)
            : (assetSpec.kind === "e7"
              ? await fetchE7AssetBlob(assetSpec.rel, true, null)
              : await fetchDirectUrlBlob(assetSpec.url, assetSpec.category, true));
          if (ent.cancelled || epoch < validStreamEpoch) return null;
          if (wantRaw) {
            const px = await decodePngBytesViaImageDecoder(res.u8, needStraightAlpha, !!keepBgr);
            if (ent.cancelled || epoch < validStreamEpoch) return null;
            ent.raw = px;
            ent.bytes = px.data.byteLength;
            updateMemoryTelemetry();
            return px;
          }
          const bm = await createImageBitmap(toPngBlob(res), {
            premultiplyAlpha: needStraightAlpha ? "none" : "default",
            colorSpaceConversion: "none",
          });
          if (ent.cancelled || epoch < validStreamEpoch) { bm.close(); return null; }
          ent.bm = bm;
          ent.bytes = bm.width * bm.height * 4;
          updateMemoryTelemetry();
          return bm;
        } catch (_) {
          return null;
        }
      })();
      asyncBitmapCache.set(bk, ent);
    }

    function closeAndCancelAsyncBitmaps(minValidEpoch, keepCam, minF, maxF, keepStaticCam) {
      for (const [k, ent] of asyncBitmapCache.entries()) {
        const isKeptStatic = ent.frame === -1 && ((keepCam && ent.cam === keepCam) || (keepStaticCam && ent.cam === keepStaticCam));
        if (isKeptStatic) continue;
        const inWin = keepCam && ent.cam === keepCam && ent.frame >= minF && ent.frame <= maxF;
        if (ent.epoch < minValidEpoch || !inWin) {
          ent.cancelled = true;
          telemetry.cancelledJobsCount += 1;
          if (ent.bm) { try { ent.bm.close(); } catch (_) {} ent.bm = null; }
          ent.raw = null;
          asyncBitmapCache.delete(k);
        }
      }
      updateMemoryTelemetry();
    }

    async function acquireBitmap(assetSpec, needStraightAlpha, isPrefetch, frameStats) {
      const bk = assetSpec.key;
      if (asyncBitmapCache.has(bk)) {
        const ent = asyncBitmapCache.get(bk);
        if (!ent.isRaw) {
          asyncBitmapCache.delete(bk);
          const bm = ent.bm || await ent.promise;
          ent.bm = null;
          if (bm && !ent.cancelled) {
            if (frameStats) frameStats.lookaheadHit = true;
            updateMemoryTelemetry();
            return bm;
          }
        }
      }
      const res = assetSpec.kind === "m3"
        ? await fetchM3AssetBlob(assetSpec.rel, isPrefetch, frameStats)
        : (assetSpec.kind === "e7"
          ? await fetchE7AssetBlob(assetSpec.rel, isPrefetch, frameStats)
          : await fetchDirectUrlBlob(assetSpec.url, assetSpec.category, isPrefetch));
      return await createImageBitmap(toPngBlob(res), {
        premultiplyAlpha: needStraightAlpha ? "none" : "default",
        colorSpaceConversion: "none",
      });
    }

    async function acquirePixels(assetSpec, needStraightAlpha, isPrefetch, frameStats, keepBgr) {
      const bk = assetSpec.key;
      if (asyncBitmapCache.has(bk)) {
        const ent = asyncBitmapCache.get(bk);
        if (ent.isRaw) {
          asyncBitmapCache.delete(bk);
          const px = ent.raw || await ent.promise;
          ent.raw = null;
          if (px && !ent.cancelled) {
            if (px.isBgr && !keepBgr) {
              swapBgraToRgbaInPlace(px.data, !!px.force255Pending);
              px.isBgr = false;
              px.force255Pending = false;
            }
            if (frameStats) frameStats.lookaheadHit = true;
            updateMemoryTelemetry();
            return px;
          }
        }
      }
      const res = assetSpec.kind === "m3"
        ? await fetchM3AssetBlob(assetSpec.rel, isPrefetch, frameStats)
        : (assetSpec.kind === "e7"
          ? await fetchE7AssetBlob(assetSpec.rel, isPrefetch, frameStats)
          : await fetchDirectUrlBlob(assetSpec.url, assetSpec.category, isPrefetch));
      return await decodePngBytesViaImageDecoder(res.u8, needStraightAlpha, !!keepBgr);
    }

    // =========================================================================
    // ASSET SPEC RESOLVERS (M3 / M4b / W3b / W4 / E7 Role 2 / M6-L4 Warehouse)
    // =========================================================================
    function getM3FrameRefs(cam, f) {
      const meta = IDX.frames[String(f)];
      const pre = cam === "Cam_E0_Work" ? "work_dynamic" : "lookback_dynamic";
      const cSub = meta.crateIsPreRelease ? "crate_pre" : "crate_post";
      return {
        deck_alpha: `${pre}/deck_A_T3_alpha/f${pad3(f)}.png`,
        water_rgba: `${pre}/water_V2_rgba/f${pad3(f)}.png`,
        ship_rgba: `${pre}/ship_rgba/f${pad3(meta.shipAssetF)}.png`,
        ship_rg16: `${pre}/ship_rg16/f${pad3(meta.shipAssetF)}.png`,
        worker_rgba: `${pre}/worker_rgba/f${pad3(f)}.png`,
        worker_rg16: `${pre}/worker_rg16/f${pad3(f)}.png`,
        crate_rgba: `${pre}/${cSub}_rgba/f${pad3(meta.crateAssetF)}.png`,
        crate_rg16: `${pre}/${cSub}_rg16/f${pad3(meta.crateAssetF)}.png`,
      };
    }
    function getM3Rois(cam, f) {
      if (cam === "Cam_M1_Lookback") return IDX.lookbackRois;
      return IDX.frames[String(f)].workRois;
    }
    function getShelterFrameSpecs(f) {
      const cf = Math.min(f, 136);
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
    function getRole2FrameSpecs(cam, f) {
      const r2f = worldToRole2Frame(f);
      const dir = cam === "Cam_E0_Work" ? "role2_work" : "role2_lookback";
      const roi = (cam === "Cam_E0_Work" ? CFG.role2.workRois : CFG.role2.lookbackRois)[r2f];
      const mk = (sub) => {
        const rel = `${dir}/${sub}`;
        return { kind: "e7", key: `e7:${rel}`, rel, url: bases.e7Role2Base + rel, category: "role2" };
      };
      return {
        r2Frame: r2f,
        roi,
        rgba: mk(`rgba/f${pad3(r2f)}.png`),
        rg16: mk(`rg16_id/f${pad3(r2f)}.png`),
        shadow: mk(`deck_t3_alpha/f${pad3(r2f)}.png`),
      };
    }
    function getL4FrameSpecs(f, lodTier) {
      const ff = pad3(f);
      const tier = (lodTier || state.l4LodTier) === "B" ? "B" : "A";
      const pA = bases.l4Base + L4_CFG.runtimePrefix;
      const pB = bases.e8L4Base + E8_CFG.tierBPrefix;
      const isB = tier === "B";
      return {
        frame: f,
        tier,
        floorShadow: { kind: "direct", key: `l4:shd:${ff}`, url: `${pA}floor_shadow/f${ff}.png`, category: "l4" },
        actorRgba: { kind: "direct", key: `l4:actR:${tier}:${ff}`, url: `${isB ? pB : pA}actor_rgba/f${ff}.png`, category: isB ? "e8" : "l4" },
        actorRg16: { kind: "direct", key: `l4:actZ:${tier}:${ff}`, url: `${isB ? pB : pA}actor_rg16_id/f${ff}.png`, category: isB ? "e8" : "l4" },
      };
    }
    function getOceanFrameSpecs(f) {
      const ff = pad3(f);
      const p = bases.g1OceanBase + G1_CFG.runtimePrefix;
      const fm = G1_CFG.frames[f];
      return {
        frame: f,
        actorRoi: fm.actorRoi,
        shadowRoi: fm.shadowRoi,
        seabedShadow: { kind: "direct", key: `g1:shd:${ff}`, url: `${p}seabed_shadow/f${ff}.png`, category: "ocean" },
        actorRgba: { kind: "direct", key: `g1:actR:${ff}`, url: `${p}actor_rgba/f${ff}.png`, category: "ocean" },
        actorRg16: { kind: "direct", key: `g1:actZ:${ff}`, url: `${p}actor_rg16_id/f${ff}.png`, category: "ocean" },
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
    function getW4SpecsForCam(cam) {
      const c = CFG.w4Facade.cameras[cam];
      if (!c) return null;
      const b = bases.w4Base;
      return {
        roi: c.roi,
        halfRes: !!c.halfRes,
        bridge: { kind: "direct", key: "w4:" + c.maskRgba, url: b + c.maskRgba, category: "w4" },
        waterline: { kind: "direct", key: "w4:" + c.waterlineL8, url: b + c.waterlineL8, category: "w4" },
        writable: c.writableL8 ? { kind: "direct", key: "w4:" + c.writableL8, url: b + c.writableL8, category: "w4" } : null,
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
          plBm.close(); zBm.close(); shRgbaBm.close(); shRg16Bm.close();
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
          const obj = { cam, cfg: { neighbor8: true }, plateU8: pl.data, plateLin, statZ, shipObj, compKey: "dry|w4off", compPlateU8: null, compPlateLin: null, compBytes: 0, bytes };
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
        plBm.close(); zBm.close(); dkBm.close(); shBm.close(); wtBm.close();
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
        const obj = { cam, cfg, plateU8: pl.data, plateLin, statZ, deckAllowed, waterAllowed, compKey: "dry|w4off", compPlateU8: null, compPlateLin: null, compBytes: 0, bytes };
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
        let o;
        if (state.imgDecEnabled) {
          o = await acquirePixels(spec, !spec.isL8, isPrefetch, frameStats);
        } else {
          const bm = await acquireBitmap(spec, !spec.isL8, isPrefetch, frameStats);
          o = extractPixelsFromBitmap(bm, !spec.isL8);
          bm.close();
        }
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

    async function ensureW4MasksCpu(cam, isPrefetch, frameStats) {
      if (w4CpuCache.has(cam)) return w4CpuCache.get(cam);
      const specs = getW4SpecsForCam(cam);
      if (!specs) return null;
      const ik = "w4Cpu:" + cam;
      if (inFlightDecodes.has(ik)) return inFlightDecodes.get(ik);
      const p = (async () => {
        let brO, wlO, wrO;
        if (state.imgDecEnabled) {
          [brO, wlO, wrO] = await Promise.all([
            acquirePixels(specs.bridge, true, isPrefetch, frameStats),
            acquirePixels(specs.waterline, false, isPrefetch, frameStats),
            specs.writable ? acquirePixels(specs.writable, false, isPrefetch, frameStats) : Promise.resolve(null),
          ]);
        } else {
          const [brBm, wlBm, wrBm] = await Promise.all([
            acquireBitmap(specs.bridge, true, isPrefetch, frameStats),
            acquireBitmap(specs.waterline, false, isPrefetch, frameStats),
            specs.writable ? acquireBitmap(specs.writable, false, isPrefetch, frameStats) : Promise.resolve(null),
          ]);
          brO = extractPixelsFromBitmap(brBm, true);
          wlO = extractPixelsFromBitmap(wlBm, false);
          wrO = wrBm ? extractPixelsFromBitmap(wrBm, false) : null;
          brBm.close(); wlBm.close(); if (wrBm) wrBm.close();
        }

        const rw = specs.roi[2], rh = specs.roi[3];
        const wlRaw = new Uint8Array(wlO.w * wlO.h);
        for (let i = 0; i < wlRaw.length; i++) wlRaw[i] = wlO.data[i * 4];

        let rgbaFull, wlFull;
        if (specs.halfRes) {
          rgbaFull = upscaleBilinearRgba(brO.data, brO.w, brO.h, rw, rh);
          wlFull = upscaleBilinearL8(wlRaw, wlO.w, wlO.h, rw, rh);
          for (let i = 0; i < rw * rh; i++) rgbaFull[i * 4 + 3] = wrO.data[i * 4];
        } else {
          rgbaFull = brO.data;
          wlFull = wlRaw;
        }
        const ent = { cam, roi: specs.roi, rgbaFull, wlFull, bytes: rgbaFull.byteLength + wlFull.byteLength };
        w4CpuCache.set(cam, ent);
        updateMemoryTelemetry();
        return ent;
      })();
      inFlightDecodes.set(ik, p);
      try { return await p; } finally { inFlightDecodes.delete(ik); }
    }

    async function ensureStaticWeatheredPlateCpu(st, cam, frameStats) {
      const ck = staticCompositeKey(cam);
      if (ck === "dry|w4off") {
        return { plateU8: st.plateU8, plateLin: st.plateLin, compKey: ck };
      }
      if (st.compKey === ck && st.compPlateU8 && st.compPlateLin) {
        return { plateU8: st.compPlateU8, plateLin: st.compPlateLin, compKey: ck };
      }
      const needWet = isWetActive();
      const needW4 = isW4ActiveForCam(cam);
      const [wetMasks, w4Masks] = await Promise.all([
        needWet ? ensureWetnessMasksCpu(cam, false, frameStats) : Promise.resolve(null),
        needW4 ? ensureW4MasksCpu(cam, false, frameStats) : Promise.resolve(null),
      ]);
      if (!st.compPlateU8) {
        st.compPlateU8 = new Uint8ClampedArray(st.plateU8.length);
        st.compPlateLin = new Float32Array(st.plateLin.length);
        st.compBytes = st.compPlateU8.byteLength + st.compPlateLin.byteLength;
      }
      st.compPlateU8.set(st.plateU8);
      st.compPlateLin.set(st.plateLin);

      // Layer 0a: W4 Bridge Facade Weathering (disjoint from W3b)
      if (needW4 && w4Masks) {
        applyW4FacadeCpu(
          st.compPlateU8, st.compPlateLin, st.plateU8, w4Masks.roi,
          w4Masks.rgbaFull, w4Masks.wlFull, CFG.w4Facade.material,
          state.rainWetness, state.dryTimeMin, state.w4Age, state.w4Maint
        );
      }
      // Layer 0b: W3b Surface Wetness (stone quay + wooden jetty)
      if (needWet && wetMasks) {
        const mats = CFG.weathering.materials;
        applySurfaceWetnessCpu(st.compPlateU8, st.compPlateLin, st.plateU8, wetMasks.stone.roi, wetMasks.stone.data, wetMasks.stone.isL8, wetMasks.stone.constRgbU8, mats.stone_quay, state.rainWetness, state.dryTimeMin);
        applySurfaceWetnessCpu(st.compPlateU8, st.compPlateLin, st.plateU8, wetMasks.wood.roi, wetMasks.wood.data, wetMasks.wood.isL8, wetMasks.wood.constRgbU8, mats.wood_jetty, state.rainWetness, state.dryTimeMin);
      }
      st.compKey = ck;
      updateMemoryTelemetry();
      return { plateU8: st.compPlateU8, plateLin: st.compPlateLin, compKey: ck };
    }

    async function getDyn1ChCpu(spec, kind, cam, f, isPrefetch, frameStats) {
      if (dynCpuCache.has(spec.key)) { const h = dynCpuCache.get(spec.key); h.frames.add(f); h.lastUsedSeq = ++lruSeq; return h; }
      if (inFlightDecodes.has(spec.key)) return inFlightDecodes.get(spec.key);
      const p = (async () => {
        const bm = await acquireBitmap(spec, false, isPrefetch, frameStats);
        const o = extractPixelsFromBitmap(bm, false);
        bm.close();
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
        bm.close();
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
        rBm.close(); zBm.close();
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
    // GPU RESOURCE LOADERS (WebGL2 Multi-Pass — ZERO readerGl.readPixels!)
    // =========================================================================
    function runPass0PackMasks(dkTex, shTex, wtTex) {
      const packed = allocGlRgba8Tex(IMG_W, IMG_H);
      gl.bindFramebuffer(gl.FRAMEBUFFER, scratchFbo);
      gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, packed.tex, 0);
      gl.disable(gl.SCISSOR_TEST);
      gl.viewport(0, 0, IMG_W, IMG_H);
      gl.useProgram(packProg);
      gl.bindVertexArray(glVao);
      gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, dkTex.tex); gl.uniform1i(packLocs.uDeckMask, 0);
      gl.activeTexture(gl.TEXTURE1); gl.bindTexture(gl.TEXTURE_2D, shTex.tex); gl.uniform1i(packLocs.uShadowMask, 1);
      gl.activeTexture(gl.TEXTURE2); gl.bindTexture(gl.TEXTURE_2D, wtTex.tex); gl.uniform1i(packLocs.uWaterMask, 2);
      gl.drawArrays(gl.TRIANGLES, 0, 3);
      gl.bindFramebuffer(gl.FRAMEBUFFER, null);
      gl.deleteTexture(dkTex.tex);
      gl.deleteTexture(shTex.tex);
      gl.deleteTexture(wtTex.tex);
      return packed;
    }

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
          const plate = uploadBitmapToGlTex(plBm, frameStats, false);
          const statRg16 = uploadBitmapToGlTex(zBm, frameStats, false);
          const shipRgba = uploadBitmapToGlTex(shRgbaBm, frameStats, false);
          const shipRg16 = uploadBitmapToGlTex(shRg16Bm, frameStats, false);
          plBm.close(); zBm.close(); shRgbaBm.close(); shRg16Bm.close();
          const obj = { cam, cfg: { neighbor8: true }, plate, statRg16, staticMasks: null, shipRgba, shipRg16, compKey: "dry|w4off", compTex: null, compBytes: 0, bytes: plate.bytes + statRg16.bytes + shipRgba.bytes + shipRg16.bytes };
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
        const plate = uploadBitmapToGlTex(plBm, frameStats, false);
        const statRg16 = uploadBitmapToGlTex(zBm, frameStats, false);
        const dkTex = uploadBitmapToGlTex(dkBm, frameStats, false);
        const shTex = uploadBitmapToGlTex(shBm, frameStats, false);
        const wtTex = uploadBitmapToGlTex(wtBm, frameStats, false);
        plBm.close(); zBm.close(); dkBm.close(); shBm.close(); wtBm.close();
        // Pass 0: pack 3 binary masks into 1 RGBA8 texture (saves 2 texture units & 7.75 MiB VRAM!)
        const staticMasks = runPass0PackMasks(dkTex, shTex, wtTex);
        const obj = { cam, cfg, plate, statRg16, staticMasks, compKey: "dry|w4off", compTex: null, compBytes: 0, bytes: plate.bytes + statRg16.bytes + staticMasks.bytes };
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
        const t = uploadBitmapToGlTex(bm, frameStats, false);
        bm.close();
        const ent = { cam, surface: surfaceName, roi: spec.roi, isL8: spec.isL8, constRgbU8: spec.constRgbU8, ...t };
        wetnessGpuCache.set(spec.url, ent);
        updateMemoryTelemetry();
        return ent;
      };
      const [stone, wood] = await Promise.all([loadOne(specs.stone, "stone_quay"), loadOne(specs.wood, "wood_jetty")]);
      return { stone, wood };
    }

    async function ensureW4MasksGpu(cam, isPrefetch, frameStats) {
      if (w4GpuCache.has(cam)) return w4GpuCache.get(cam);
      const specs = getW4SpecsForCam(cam);
      if (!specs) return null;
      const ik = "w4Gpu:" + cam;
      if (inFlightDecodes.has(ik)) return inFlightDecodes.get(ik);
      const p = (async () => {
        const [brBm, wlBm, wrBm] = await Promise.all([
          acquireBitmap(specs.bridge, true, isPrefetch, frameStats),
          acquireBitmap(specs.waterline, false, isPrefetch, frameStats),
          specs.writable ? acquireBitmap(specs.writable, false, isPrefetch, frameStats) : Promise.resolve(null),
        ]);
        // Half-res M1 bridge & waterline use gl.LINEAR for exact PIL-bilinear upscale; native writable uses gl.NEAREST!
        const bridge = uploadBitmapToGlTex(brBm, frameStats, specs.halfRes);
        const waterline = uploadBitmapToGlTex(wlBm, frameStats, specs.halfRes);
        const writable = wrBm ? uploadBitmapToGlTex(wrBm, frameStats, false) : null;
        brBm.close(); wlBm.close(); if (wrBm) wrBm.close();
        const ent = {
          cam, roi: specs.roi, halfRes: specs.halfRes,
          bridge, waterline, writable,
          bytes: bridge.bytes + waterline.bytes + (writable ? writable.bytes : 0),
        };
        w4GpuCache.set(cam, ent);
        updateMemoryTelemetry();
        return ent;
      })();
      inFlightDecodes.set(ik, p);
      try { return await p; } finally { inFlightDecodes.delete(ik); }
    }

    function runPass1StaticWeather(stG, cam, wetG, w4G) {
      const ck = staticCompositeKey(cam);
      if (ck === "dry|w4off") return { tex: stG.plate.tex, ms: 0 };
      if (stG.compKey === ck && stG.compTex) return { tex: stG.compTex.tex, ms: 0 };

      const t0 = performance.now();
      if (!stG.compTex) {
        stG.compTex = allocGlRgba8Tex(IMG_W, IMG_H);
        stG.compBytes = stG.compTex.bytes;
        updateMemoryTelemetry();
      }
      gl.bindFramebuffer(gl.FRAMEBUFFER, scratchFbo);
      gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, stG.compTex.tex, 0);
      gl.disable(gl.SCISSOR_TEST);
      gl.viewport(0, 0, IMG_W, IMG_H);
      gl.useProgram(staticProg);
      gl.bindVertexArray(glVao);

      const bindU = (u, loc, tex) => {
        gl.activeTexture(gl.TEXTURE0 + u);
        gl.bindTexture(gl.TEXTURE_2D, tex || dummyTex);
        gl.uniform1i(loc, u);
      };
      bindU(0, staticLocs.uPlate, stG.plate.tex);
      bindU(1, staticLocs.uWetStone, wetG ? wetG.stone.tex : dummyTex);
      bindU(2, staticLocs.uWetWood, wetG ? wetG.wood.tex : dummyTex);
      bindU(3, staticLocs.uW4Bridge, w4G ? w4G.bridge.tex : dummyTex);
      bindU(4, staticLocs.uW4Waterline, w4G ? w4G.waterline.tex : dummyTex);
      bindU(5, staticLocs.uW4Writable, (w4G && w4G.writable) ? w4G.writable.tex : dummyTex);

      gl.uniform4iv(staticLocs.uWetStoneRoi, wetG ? wetG.stone.roi : [0, 0, 0, 0]);
      gl.uniform4iv(staticLocs.uWetWoodRoi, wetG ? wetG.wood.roi : [0, 0, 0, 0]);
      gl.uniform4iv(staticLocs.uW4Roi, w4G ? w4G.roi : [0, 0, 0, 0]);

      gl.uniform1i(staticLocs.uEnableWet, (wetG && isWetActive()) ? 1 : 0);
      const useConstWood = !!(wetG && wetG.wood.isL8 && wetG.wood.constRgbU8);
      gl.uniform1i(staticLocs.uWoodUseConstRgb, useConstWood ? 1 : 0);
      const wc = useConstWood ? wetG.wood.constRgbU8 : [0, 255, 255];
      gl.uniform3f(staticLocs.uWoodConstRgb, wc[0] / 255, wc[1] / 255, wc[2] / 255);

      gl.uniform1i(staticLocs.uEnableW4, (w4G && isW4ActiveForCam(cam)) ? 1 : 0);
      gl.uniform1i(staticLocs.uW4HalfRes, (w4G && w4G.halfRes) ? 1 : 0);

      gl.uniform1f(staticLocs.uRainWetness, state.rainWetness);
      gl.uniform1f(staticLocs.uDryTimeMin, state.dryTimeMin);
      gl.uniform1f(staticLocs.uW4Age, state.w4Age);
      gl.uniform1f(staticLocs.uW4Maint, state.w4Maint);

      const ms = CFG.weathering.materials.stone_quay;
      const mw = CFG.weathering.materials.wood_jetty;
      gl.uniform4f(staticLocs.uStoneP0, ms.capacity_base, ms.capacity_retain_scale, ms.front_width, ms.evap_rate);
      gl.uniform4f(staticLocs.uStoneP1, ms.wet_darken_max, ms.puddle_extra_darken, ms.sat_boost, ms.capillary_rim_darken);
      gl.uniform4f(staticLocs.uStoneP2, ms.cool_sky_tint[0], ms.cool_sky_tint[1], ms.cool_sky_tint[2], ms.shadow_floor_guard);
      gl.uniform4f(staticLocs.uWoodP0, mw.capacity_base, mw.capacity_retain_scale, mw.front_width, mw.evap_rate);
      gl.uniform4f(staticLocs.uWoodP1, mw.wet_darken_max, mw.puddle_extra_darken, mw.sat_boost, mw.capillary_rim_darken);
      gl.uniform4f(staticLocs.uWoodP2, mw.cool_sky_tint[0], mw.cool_sky_tint[1], mw.cool_sky_tint[2], mw.shadow_floor_guard);

      const m4 = CFG.w4Facade.material;
      gl.uniform4f(staticLocs.uW4P0, m4.grime_darken_max, m4.moss_darken_max, m4.maint_scrub_upper, m4.maint_scrub_waterline);
      gl.uniform4f(staticLocs.uW4P1, m4.rain_evap_rate, m4.rain_capacity_base, m4.rain_capacity_scale, m4.rain_front_width);
      gl.uniform4f(staticLocs.uW4P2, m4.rain_darken_max, m4.rain_sat_boost, m4.shadow_floor_guard, m4.shadow_guard_knee_lin);
      gl.uniform3f(staticLocs.uW4GrimeTint, m4.grime_tint_rgb[0], m4.grime_tint_rgb[1], m4.grime_tint_rgb[2]);
      gl.uniform3f(staticLocs.uW4MossTint, m4.moss_tint_rgb[0], m4.moss_tint_rgb[1], m4.moss_tint_rgb[2]);
      gl.uniform3f(staticLocs.uW4CoolTint, m4.rain_cool_tint[0], m4.rain_cool_tint[1], m4.rain_cool_tint[2]);

      gl.drawArrays(gl.TRIANGLES, 0, 3);
      gl.bindFramebuffer(gl.FRAMEBUFFER, null);
      stG.compKey = ck;
      telemetry.glPass1Rebuilds += 1;
      return { tex: stG.compTex.tex, ms: performance.now() - t0 };
    }

    async function getDynGpuTex(spec, kind, cam, f, needStraightAlpha, isPrefetch, frameStats) {
      const gk = "gpu:" + spec.key;
      if (dynGpuCache.has(gk)) { const h = dynGpuCache.get(gk); h.frames.add(f); h.lastUsedSeq = ++lruSeq; return h; }
      if (inFlightDecodes.has(gk)) return inFlightDecodes.get(gk);
      const p = (async () => {
        const bm = await acquireBitmap(spec, needStraightAlpha, isPrefetch, frameStats);
        const t = uploadBitmapToGlTex(bm, frameStats, false);
        bm.close();
        const ent = { kind, cam, frames: new Set([f]), ...t, lastUsedSeq: ++lruSeq, pinned: false };
        dynGpuCache.set(gk, ent);
        updateMemoryTelemetry();
        return ent;
      })();
      inFlightDecodes.set(gk, p);
      try { return await p; } finally { inFlightDecodes.delete(gk); }
    }

    // =========================================================================
    // M6-L4 WAREHOUSE ZERO-COPY ON-DEMAND LOADERS (NEVER CALLED DURING L0-L3!)
    // =========================================================================
    function decodeL4Rg16Id(u8, w, h, isBgr) {
      const n = w * h;
      const z = new Float32Array(n);
      const id = new Uint8Array(n);
      if (isBgr) {
        for (let i = 0; i < n; i++) {
          const k = i << 2;
          const q = (u8[k + 2] << 8) | u8[k + 1];
          z[i] = (q > 0 && q < 65535) ? q * DEPTH_STEP_M : 1e6;
          id[i] = u8[k];
        }
      } else {
        for (let i = 0; i < n; i++) {
          const k = i << 2;
          const q = (u8[k] << 8) | u8[k + 1];
          z[i] = (q > 0 && q < 65535) ? q * DEPTH_STEP_M : 1e6;
          id[i] = u8[k + 2];
        }
      }
      return { z, id };
    }

    function computeAlphaBbox(rgba, w, h) {
      let x0 = w, y0 = h, x1 = 0, y1 = 0;
      if (IS_LITTLE_ENDIAN && (rgba.byteOffset & 3) === 0 && (rgba.byteLength & 3) === 0) {
        const u32 = new Uint32Array(rgba.buffer, rgba.byteOffset, rgba.byteLength >>> 2);
        for (let y = 0; y < h; y++) {
          const row = y * w;
          let rowMin = -1, rowMax = -1;
          for (let x = 0; x < w; x++) {
            if ((u32[row + x] & 0xff000000) !== 0) { rowMin = x; break; }
          }
          if (rowMin < 0) continue;
          for (let x = w - 1; x >= rowMin; x--) {
            if ((u32[row + x] & 0xff000000) !== 0) { rowMax = x + 1; break; }
          }
          if (y < y0) y0 = y;
          if (y + 1 > y1) y1 = y + 1;
          if (rowMin < x0) x0 = rowMin;
          if (rowMax > x1) x1 = rowMax;
        }
      } else {
        for (let y = 0; y < h; y++) {
          const row = y * w;
          for (let x = 0; x < w; x++) {
            if (rgba[((row + x) << 2) + 3] !== 0) {
              if (x < x0) x0 = x;
              if (x + 1 > x1) x1 = x + 1;
              if (y < y0) y0 = y;
              if (y + 1 > y1) y1 = y + 1;
            }
          }
        }
      }
      if (x1 <= x0 || y1 <= y0) return [0, 0, 0, 0];
      return [x0, y0, x1, y1];
    }

    // Exact 1-pass 3x3 min AA fringe fill matching M6-L4 step3_composite_audit_and_boards.py (0 LSB!)
    // Operates strictly inside 1-px-padded non-zero alpha bbox (mathematically identical to full-frame, ~8x faster & ~7x less RAM!)
    function decodeL4ActorTight(azU8, isBgr, arRgba, w, h, bbox) {
      const [ax0, ay0, ax1, ay1] = bbox;
      if (ax1 <= ax0 || ay1 <= ay0) {
        return { px0: 0, py0: 0, pw: 0, ph: 0, z: new Float32Array(0), id: new Uint8Array(0), zEff: new Float32Array(0) };
      }
      const px0 = ax0 > 0 ? ax0 - 1 : 0;
      const py0 = ay0 > 0 ? ay0 - 1 : 0;
      const px1 = ax1 < w ? ax1 + 1 : w;
      const py1 = ay1 < h ? ay1 + 1 : h;
      const pw = px1 - px0;
      const ph = py1 - py0;
      const n = pw * ph;
      const z = new Float32Array(n);
      const id = new Uint8Array(n);
      if (isBgr) {
        for (let y = py0; y < py1; y++) {
          const sRow = y * w, dRow = (y - py0) * pw;
          for (let x = px0; x < px1; x++) {
            const k = (sRow + x) << 2;
            const li = dRow + (x - px0);
            const q = (azU8[k + 2] << 8) | azU8[k + 1];
            z[li] = (q > 0 && q < 65535) ? q * DEPTH_STEP_M : 1e6;
            id[li] = azU8[k];
          }
        }
      } else {
        for (let y = py0; y < py1; y++) {
          const sRow = y * w, dRow = (y - py0) * pw;
          for (let x = px0; x < px1; x++) {
            const k = (sRow + x) << 2;
            const li = dRow + (x - px0);
            const q = (azU8[k] << 8) | azU8[k + 1];
            z[li] = (q > 0 && q < 65535) ? q * DEPTH_STEP_M : 1e6;
            id[li] = azU8[k + 2];
          }
        }
      }
      const zEff = new Float32Array(n);
      for (let y = ay0; y < ay1; y++) {
        const sRow = y * w, dRow = (y - py0) * pw;
        const ny0 = y > py0 ? (y - 1 - py0) : 0;
        const ny1 = y + 1 < py1 ? (y + 1 - py0) : (ph - 1);
        for (let x = ax0; x < ax1; x++) {
          const li = dRow + (x - px0);
          if (id[li] > 0) {
            zEff[li] = z[li];
          } else if (arRgba[((sRow + x) << 2) + 3] === 0) {
            zEff[li] = 1e6;
          } else {
            const nx0 = x > px0 ? (x - 1 - px0) : 0;
            const nx1 = x + 1 < px1 ? (x + 1 - px0) : (pw - 1);
            let mn = 1e6;
            for (let ny = ny0; ny <= ny1; ny++) {
              const nrow = ny * pw;
              for (let nx = nx0; nx <= nx1; nx++) {
                const v = z[nrow + nx];
                if (v < mn) mn = v;
              }
            }
            zEff[li] = mn;
          }
        }
      }
      return { px0, py0, pw, ph, z, id, zEff };
    }

    async function ensureL4StaticCpu(isPrefetch, frameStats) {
      if (!l4StaticCpu) {
        const ik = "l4CpuSt";
        if (inFlightDecodes.has(ik)) {
          await inFlightDecodes.get(ik);
        } else {
          const p = (async () => {
            const sf = L4_CFG.staticFiles;
            const sPl = { kind: "direct", key: "l4:st:plate", url: bases.l4Base + sf.plate, category: "l4" };
            const sRg = { kind: "direct", key: "l4:st:rg16", url: bases.l4Base + sf.staticRg16, category: "l4" };
            const sFl = { kind: "direct", key: "l4:st:flrecv", url: bases.l4Base + sf.floorReceiverMask, category: "l4" };
            let pl, zO, fl;
            if (state.imgDecEnabled) {
              [pl, zO, fl] = await Promise.all([
                acquirePixels(sPl, false, isPrefetch, frameStats, false),
                acquirePixels(sRg, false, isPrefetch, frameStats, true),
                acquirePixels(sFl, false, isPrefetch, frameStats, true),
              ]);
            } else {
              const [plBm, zBm, flBm] = await Promise.all([
                acquireBitmap(sPl, false, isPrefetch, frameStats),
                acquireBitmap(sRg, false, isPrefetch, frameStats),
                acquireBitmap(sFl, false, isPrefetch, frameStats),
              ]);
              pl = extractPixelsFromBitmap(plBm, false);
              zO = extractPixelsFromBitmap(zBm, false);
              fl = extractPixelsFromBitmap(flBm, false);
              plBm.close(); zBm.close(); flBm.close();
            }
            const n = IMG_W * IMG_H;
            const plateLin = new Float32Array(n * 3);
            for (let i = 0; i < n; i++) {
              const k = i << 2;
              plateLin[i * 3] = SRGB_TO_LIN[pl.data[k]];
              plateLin[i * 3 + 1] = SRGB_TO_LIN[pl.data[k + 1]];
              plateLin[i * 3 + 2] = SRGB_TO_LIN[pl.data[k + 2]];
            }
            const { z: statZ, id: statId } = decodeL4Rg16Id(zO.data, zO.w, zO.h, !!zO.isBgr);
            // Valid receivers: l4_floor_receiver_mask >= 128 (ID 21, 41) OR cargo bench ID == 45 (0 px outside {21,41,45}!)
            const recvAllow = new Uint8Array(n);
            for (let i = 0; i < n; i++) {
              recvAllow[i] = (fl.data[i << 2] >= 128 || statId[i] === 45) ? 1 : 0;
            }
            const baseBytes = pl.data.byteLength + plateLin.byteLength + statZ.byteLength + statId.byteLength + recvAllow.byteLength;
            l4StaticCpu = {
              plateU8: pl.data, plateLin, statZ, statId, recvAllow,
              bronzePlateU8: null, bronzePlateLin: null, bronzeBytes: 0,
              w5MaskU8: null, w5MaskBytes: 0,
              w5Key: null, w5PlateU8: null, w5PlateLin: null, w5CompBytes: 0,
              baseBytes, bytes: baseBytes,
            };
            updateMemoryTelemetry();
            return l4StaticCpu;
          })();
          inFlightDecodes.set(ik, p);
          try { await p; } finally { inFlightDecodes.delete(ik); }
        }
      }
      if (!l4StaticCpu) return null;

      // Lazy zero-copy E8-L4 static bronze base plate (loaded ONLY when l4BronzeEnabled === true!)
      const needBronze = state.l4BronzeEnabled && !l4StaticCpu.bronzePlateU8;
      // Lazy zero-copy E8-L4 single RGBA8 W5 mask (loaded ONLY when W5 is active!)
      const needW5Mask = isL4W5Active() && !l4StaticCpu.w5MaskU8;
      if (needBronze || needW5Mask) {
        const sBr = { kind: "direct", key: "e8:st:bronzePlate", url: bases.e8L4Base + E8_CFG.bronzePlate, category: "e8" };
        const sWm = { kind: "direct", key: "e8:st:w5Mask", url: bases.e8L4Base + E8_CFG.w5MaskRgba, category: "e8" };
        const loadOne = async (spec, straight) => {
          if (state.imgDecEnabled) return await acquirePixels(spec, straight, isPrefetch, frameStats, false);
          const bm = await acquireBitmap(spec, straight, isPrefetch, frameStats);
          const o = extractPixelsFromBitmap(bm, straight);
          bm.close();
          return o;
        };
        const [brO, wmO] = await Promise.all([
          needBronze ? loadOne(sBr, false) : Promise.resolve(null),
          needW5Mask ? loadOne(sWm, true) : Promise.resolve(null),
        ]);
        if (l4StaticCpu) {
          if (brO && !l4StaticCpu.bronzePlateU8) {
            const n = IMG_W * IMG_H;
            const bLin = new Float32Array(n * 3);
            for (let i = 0; i < n; i++) {
              const k = i << 2;
              bLin[i * 3] = SRGB_TO_LIN[brO.data[k]];
              bLin[i * 3 + 1] = SRGB_TO_LIN[brO.data[k + 1]];
              bLin[i * 3 + 2] = SRGB_TO_LIN[brO.data[k + 2]];
            }
            l4StaticCpu.bronzePlateU8 = brO.data;
            l4StaticCpu.bronzePlateLin = bLin;
            l4StaticCpu.bronzeBytes = brO.data.byteLength + bLin.byteLength;
          }
          if (wmO && !l4StaticCpu.w5MaskU8) {
            l4StaticCpu.w5MaskU8 = wmO.data;
            l4StaticCpu.w5MaskBytes = wmO.data.byteLength;
          }
          l4StaticCpu.bytes = l4StaticCpu.baseBytes + l4StaticCpu.bronzeBytes + l4StaticCpu.w5MaskBytes + l4StaticCpu.w5CompBytes;
          updateMemoryTelemetry();
        }
      }
      return l4StaticCpu;
    }

    function resolveL4ActivePlateCpu(stL4) {
      const baseU8 = (state.l4BronzeEnabled && stL4.bronzePlateU8) ? stL4.bronzePlateU8 : stL4.plateU8;
      const baseLin = (state.l4BronzeEnabled && stL4.bronzePlateLin) ? stL4.bronzePlateLin : stL4.plateLin;
      const w5k = l4W5StateKey();
      if (!isL4W5Active() || !stL4.w5MaskU8) {
        return { plateU8: baseU8, plateLin: baseLin, w5Key: w5k };
      }
      if (stL4.w5Key === w5k && stL4.w5PlateU8 && stL4.w5PlateLin) {
        return { plateU8: stL4.w5PlateU8, plateLin: stL4.w5PlateLin, w5Key: w5k };
      }
      if (!stL4.w5PlateU8) {
        stL4.w5PlateU8 = new Uint8ClampedArray(baseU8.length);
        stL4.w5PlateLin = new Float32Array(baseLin.length);
        stL4.w5CompBytes = stL4.w5PlateU8.byteLength + stL4.w5PlateLin.byteLength;
        stL4.bytes = stL4.baseBytes + stL4.bronzeBytes + stL4.w5MaskBytes + stL4.w5CompBytes;
        updateMemoryTelemetry();
      }
      applyW5L4WeatheringCpu(
        stL4.w5PlateU8, stL4.w5PlateLin, baseU8, baseLin, stL4.w5MaskU8, E8_CFG.w5Params,
        state.l4W5Dust, state.l4W5Damp, state.l4W5Age, state.l4W5Maint, state.l4W5EnableB
      );
      stL4.w5Key = w5k;
      return { plateU8: stL4.w5PlateU8, plateLin: stL4.w5PlateLin, w5Key: w5k };
    }

    async function ensureL4StaticGpu(isPrefetch, frameStats) {
      if (!l4StaticGpu) {
        const ik = "l4GpuSt";
        if (inFlightDecodes.has(ik)) {
          await inFlightDecodes.get(ik);
        } else {
          const p = (async () => {
            const sf = L4_CFG.staticFiles;
            const [plBm, zBm, flBm] = await Promise.all([
              acquireBitmap({ kind: "direct", key: "l4:st:plate", url: bases.l4Base + sf.plate, category: "l4" }, false, isPrefetch, frameStats),
              acquireBitmap({ kind: "direct", key: "l4:st:rg16", url: bases.l4Base + sf.staticRg16, category: "l4" }, false, isPrefetch, frameStats),
              acquireBitmap({ kind: "direct", key: "l4:st:flrecv", url: bases.l4Base + sf.floorReceiverMask, category: "l4" }, false, isPrefetch, frameStats),
            ]);
            const plate = uploadBitmapToGlTex(plBm, frameStats, false);
            const statRg16 = uploadBitmapToGlTex(zBm, frameStats, false);
            const floorRecv = uploadBitmapToGlTex(flBm, frameStats, false);
            plBm.close(); zBm.close(); flBm.close();
            const baseBytes = plate.bytes + statRg16.bytes + floorRecv.bytes;
            l4StaticGpu = { plate, statRg16, floorRecv, bronzePlate: null, w5Mask: null, baseBytes, bytes: baseBytes };
            updateMemoryTelemetry();
            return l4StaticGpu;
          })();
          inFlightDecodes.set(ik, p);
          try { await p; } finally { inFlightDecodes.delete(ik); }
        }
      }
      if (!l4StaticGpu) return null;

      const needBronze = state.l4BronzeEnabled && !l4StaticGpu.bronzePlate;
      const needW5Mask = isL4W5Active() && !l4StaticGpu.w5Mask;
      if (needBronze || needW5Mask) {
        const [brBm, wmBm] = await Promise.all([
          needBronze ? acquireBitmap({ kind: "direct", key: "e8:st:bronzePlate", url: bases.e8L4Base + E8_CFG.bronzePlate, category: "e8" }, false, isPrefetch, frameStats) : Promise.resolve(null),
          needW5Mask ? acquireBitmap({ kind: "direct", key: "e8:st:w5Mask", url: bases.e8L4Base + E8_CFG.w5MaskRgba, category: "e8" }, true, isPrefetch, frameStats) : Promise.resolve(null),
        ]);
        if (l4StaticGpu) {
          if (brBm && !l4StaticGpu.bronzePlate) l4StaticGpu.bronzePlate = uploadBitmapToGlTex(brBm, frameStats, false);
          if (wmBm && !l4StaticGpu.w5Mask) l4StaticGpu.w5Mask = uploadBitmapToGlTex(wmBm, frameStats, false);
          l4StaticGpu.bytes = l4StaticGpu.baseBytes
            + (l4StaticGpu.bronzePlate ? l4StaticGpu.bronzePlate.bytes : 0)
            + (l4StaticGpu.w5Mask ? l4StaticGpu.w5Mask.bytes : 0);
          updateMemoryTelemetry();
        }
        if (brBm) brBm.close();
        if (wmBm) wmBm.close();
      }
      return l4StaticGpu;
    }

    async function getL4FrameCpu(f, lodTier, needShadow, needActor, isPrefetch, frameStats) {
      const tier = lodTier === "B" ? "B" : "A";
      const actSlot = tier === "B" ? "actorB" : "actorA";
      let ent = l4DynCpuCache.get(f);
      const missSh = needShadow && (!ent || !ent.shadow);
      const missAct = needActor && (!ent || !ent[actSlot]);
      if (!missSh && !missAct) {
        if (ent) ent.lastUsedSeq = ++lruSeq;
        return ent || { frame: f, shadow: null, actorA: null, actorB: null, bytes: 0, lastUsedSeq: ++lruSeq };
      }
      const ik = `l4CpuF:${tier}:${f}:${missSh?1:0}:${missAct?1:0}`;
      if (inFlightDecodes.has(ik)) return inFlightDecodes.get(ik);
      const p = (async () => {
        const sp = getL4FrameSpecs(f, tier);
        let shO = null, arO = null, azO = null;
        if (state.imgDecEnabled) {
          [shO, arO, azO] = await Promise.all([
            missSh ? acquirePixels(sp.floorShadow, true, isPrefetch, frameStats, false) : Promise.resolve(null),
            missAct ? acquirePixels(sp.actorRgba, true, isPrefetch, frameStats, false) : Promise.resolve(null),
            missAct ? acquirePixels(sp.actorRg16, false, isPrefetch, frameStats, true) : Promise.resolve(null),
          ]);
        } else {
          const [shBm, aRBm, aZBm] = await Promise.all([
            missSh ? acquireBitmap(sp.floorShadow, true, isPrefetch, frameStats) : Promise.resolve(null),
            missAct ? acquireBitmap(sp.actorRgba, true, isPrefetch, frameStats) : Promise.resolve(null),
            missAct ? acquireBitmap(sp.actorRg16, false, isPrefetch, frameStats) : Promise.resolve(null),
          ]);
          const straightItems = [];
          if (shBm) straightItems.push({ key: "sh", bm: shBm });
          if (aRBm) straightItems.push({ key: "ar", bm: aRBm });
          const straightMap = batchExtractStraightRgba(straightItems);
          shO = straightMap.get("sh") || null;
          arO = straightMap.get("ar") || null;
          azO = aZBm ? extractPixelsFromBitmap(aZBm, false) : null;
          if (shBm) shBm.close();
          if (aRBm) aRBm.close();
          if (aZBm) aZBm.close();
        }

        ent = l4DynCpuCache.get(f) || { frame: f, shadow: null, actorA: null, actorB: null, bytes: 0, lastUsedSeq: ++lruSeq };
        if (shO) {
          const bbox = computeAlphaBbox(shO.data, shO.w, shO.h);
          ent.shadow = { w: shO.w, h: shO.h, data: shO.data, bbox, bytes: shO.data.byteLength };
        }
        if (arO && azO) {
          const bbox = computeAlphaBbox(arO.data, arO.w, arO.h);
          const tight = decodeL4ActorTight(azO.data, !!azO.isBgr, arO.data, azO.w, azO.h, bbox);
          ent[actSlot] = {
            w: arO.w, h: arO.h, rgba: arO.data, bbox,
            px0: tight.px0, py0: tight.py0, pw: tight.pw, ph: tight.ph,
            z: tight.z, id: tight.id, zEff: tight.zEff,
            bytes: arO.data.byteLength + tight.z.byteLength + tight.id.byteLength + tight.zEff.byteLength,
          };
        }
        ent.bytes = (ent.shadow ? ent.shadow.bytes : 0)
          + (ent.actorA ? ent.actorA.bytes : 0)
          + (ent.actorB ? ent.actorB.bytes : 0);
        ent.lastUsedSeq = ++lruSeq;
        l4DynCpuCache.set(f, ent);
        updateMemoryTelemetry();
        return ent;
      })();
      inFlightDecodes.set(ik, p);
      try { return await p; } finally { inFlightDecodes.delete(ik); }
    }

    async function getL4FrameGpu(f, lodTier, needShadow, needActor, isPrefetch, frameStats) {
      const tier = lodTier === "B" ? "B" : "A";
      const rKey = tier === "B" ? "actorBRgba" : "actorARgba";
      const zKey = tier === "B" ? "actorBRg16" : "actorARg16";
      let ent = l4DynGpuCache.get(f);
      const missSh = needShadow && (!ent || !ent.shadow);
      const missAct = needActor && (!ent || !ent[rKey] || !ent[zKey]);
      if (!missSh && !missAct) {
        if (ent) ent.lastUsedSeq = ++lruSeq;
        return ent || { frame: f, shadow: null, actorARgba: null, actorARg16: null, actorBRgba: null, actorBRg16: null, bytes: 0, lastUsedSeq: ++lruSeq };
      }
      const ik = `l4GpuF:${tier}:${f}:${missSh?1:0}:${missAct?1:0}`;
      if (inFlightDecodes.has(ik)) return inFlightDecodes.get(ik);
      const p = (async () => {
        const sp = getL4FrameSpecs(f, tier);
        const [shBm, aRBm, aZBm] = await Promise.all([
          missSh ? acquireBitmap(sp.floorShadow, true, isPrefetch, frameStats) : Promise.resolve(null),
          missAct ? acquireBitmap(sp.actorRgba, true, isPrefetch, frameStats) : Promise.resolve(null),
          missAct ? acquireBitmap(sp.actorRg16, false, isPrefetch, frameStats) : Promise.resolve(null),
        ]);
        ent = l4DynGpuCache.get(f) || { frame: f, shadow: null, actorARgba: null, actorARg16: null, actorBRgba: null, actorBRg16: null, bytes: 0, lastUsedSeq: ++lruSeq };
        if (shBm) { ent.shadow = uploadBitmapToGlTex(shBm, frameStats, false); shBm.close(); }
        if (aRBm) { ent[rKey] = uploadBitmapToGlTex(aRBm, frameStats, false); aRBm.close(); }
        if (aZBm) { ent[zKey] = uploadBitmapToGlTex(aZBm, frameStats, false); aZBm.close(); }
        ent.bytes = (ent.shadow ? ent.shadow.bytes : 0)
          + (ent.actorARgba ? ent.actorARgba.bytes : 0) + (ent.actorARg16 ? ent.actorARg16.bytes : 0)
          + (ent.actorBRgba ? ent.actorBRgba.bytes : 0) + (ent.actorBRg16 ? ent.actorBRg16.bytes : 0);
        ent.lastUsedSeq = ++lruSeq;
        l4DynGpuCache.set(f, ent);
        updateMemoryTelemetry();
        return ent;
      })();
      inFlightDecodes.set(ik, p);
      try { return await p; } finally { inFlightDecodes.delete(ik); }
    }

    // =========================================================================
    // M7 G1 DEEP-SEA OCEAN HARBOR ZERO-COPY LOADERS (STRICTLY 0 B ON LAND!)
    // =========================================================================
    function decodeOceanRg16Id(u8, w, h, isBgr) {
      const n = w * h;
      const z = new Float32Array(n);
      const id = new Uint8Array(n);
      if (isBgr) {
        for (let i = 0; i < n; i++) {
          const k = i << 2;
          const q = (u8[k + 2] << 8) | u8[k + 1];
          z[i] = q < 65535 ? q * DEPTH_STEP_M : 1e9;
          id[i] = u8[k];
        }
      } else {
        for (let i = 0; i < n; i++) {
          const k = i << 2;
          const q = (u8[k] << 8) | u8[k + 1];
          z[i] = q < 65535 ? q * DEPTH_STEP_M : 1e9;
          id[i] = u8[k + 2];
        }
      }
      return { z, id };
    }

    // Exact 1-pass 3x3 min AA fringe fill matching exp_ocean_g1/scripts/step4_composite_audit_and_boards.py (0 LSB!)
    function decodeOceanActor(azU8, isBgr, arRgba, w, h) {
      const n = w * h;
      const z = new Float32Array(n);
      const id = new Uint8Array(n);
      if (isBgr) {
        for (let i = 0; i < n; i++) {
          const k = i << 2;
          const q = (azU8[k + 2] << 8) | azU8[k + 1];
          z[i] = q < 65535 ? q * DEPTH_STEP_M : 1e9;
          id[i] = azU8[k];
        }
      } else {
        for (let i = 0; i < n; i++) {
          const k = i << 2;
          const q = (azU8[k] << 8) | azU8[k + 1];
          z[i] = q < 65535 ? q * DEPTH_STEP_M : 1e9;
          id[i] = azU8[k + 2];
        }
      }
      const zEff = new Float32Array(n);
      for (let y = 0; y < h; y++) {
        const row = y * w;
        const ny0 = y > 0 ? y - 1 : 0;
        const ny1 = y + 1 < h ? y + 1 : h - 1;
        for (let x = 0; x < w; x++) {
          const i = row + x;
          if (id[i] > 0 && z[i] < 1e8) {
            zEff[i] = z[i];
          } else if (arRgba[(i << 2) + 3] === 0) {
            zEff[i] = 1e9;
          } else {
            const nx0 = x > 0 ? x - 1 : 0;
            const nx1 = x + 1 < w ? x + 1 : w - 1;
            let mn = 1e9;
            for (let ny = ny0; ny <= ny1; ny++) {
              const nrow = ny * w;
              for (let nx = nx0; nx <= nx1; nx++) {
                const v = z[nrow + nx];
                if (v < mn) mn = v;
              }
            }
            zEff[i] = mn;
          }
        }
      }
      return { z, id, zEff };
    }

    async function ensureOceanStaticCpu(isPrefetch, frameStats) {
      if (oceanStaticCpu) return oceanStaticCpu;
      const ik = "g1CpuSt";
      if (inFlightDecodes.has(ik)) return inFlightDecodes.get(ik);
      const p = (async () => {
        const sf = G1_CFG.staticFiles;
        const sPl = { kind: "direct", key: "g1:st:plate", url: bases.g1OceanBase + sf.plate, category: "ocean" };
        const sRg = { kind: "direct", key: "g1:st:rg16", url: bases.g1OceanBase + sf.staticRg16, category: "ocean" };
        let pl, zO;
        if (state.imgDecEnabled) {
          [pl, zO] = await Promise.all([
            acquirePixels(sPl, false, isPrefetch, frameStats, false),
            acquirePixels(sRg, false, isPrefetch, frameStats, true),
          ]);
        } else {
          const [plBm, zBm] = await Promise.all([
            acquireBitmap(sPl, false, isPrefetch, frameStats),
            acquireBitmap(sRg, false, isPrefetch, frameStats),
          ]);
          pl = extractPixelsFromBitmap(plBm, false);
          zO = extractPixelsFromBitmap(zBm, false);
          plBm.close(); zBm.close();
        }
        const n = IMG_W * IMG_H;
        const plateLin = new Float32Array(n * 3);
        for (let i = 0; i < n; i++) {
          const k = i << 2;
          plateLin[i * 3] = SRGB_TO_LIN[pl.data[k]];
          plateLin[i * 3 + 1] = SRGB_TO_LIN[pl.data[k + 1]];
          plateLin[i * 3 + 2] = SRGB_TO_LIN[pl.data[k + 2]];
        }
        const { z: statZ, id: statId } = decodeOceanRg16Id(zO.data, zO.w, zO.h, !!zO.isBgr);
        const bytes = pl.data.byteLength + plateLin.byteLength + statZ.byteLength + statId.byteLength;
        oceanStaticCpu = { plateU8: pl.data, plateLin, statZ, statId, bytes };
        updateMemoryTelemetry();
        return oceanStaticCpu;
      })();
      inFlightDecodes.set(ik, p);
      try { return await p; } finally { inFlightDecodes.delete(ik); }
    }

    async function ensureOceanStaticGpu(isPrefetch, frameStats) {
      if (oceanStaticGpu) return oceanStaticGpu;
      const ik = "g1GpuSt";
      if (inFlightDecodes.has(ik)) return inFlightDecodes.get(ik);
      const p = (async () => {
        const sf = G1_CFG.staticFiles;
        const [plBm, zBm] = await Promise.all([
          acquireBitmap({ kind: "direct", key: "g1:st:plate", url: bases.g1OceanBase + sf.plate, category: "ocean" }, false, isPrefetch, frameStats),
          acquireBitmap({ kind: "direct", key: "g1:st:rg16", url: bases.g1OceanBase + sf.staticRg16, category: "ocean" }, false, isPrefetch, frameStats),
        ]);
        const plate = uploadBitmapToGlTex(plBm, frameStats, false);
        const statRg16 = uploadBitmapToGlTex(zBm, frameStats, false);
        plBm.close(); zBm.close();
        oceanStaticGpu = { plate, statRg16, bytes: plate.bytes + statRg16.bytes };
        updateMemoryTelemetry();
        return oceanStaticGpu;
      })();
      inFlightDecodes.set(ik, p);
      try { return await p; } finally { inFlightDecodes.delete(ik); }
    }

    async function getOceanFrameCpu(f, needShadow, needActor, isPrefetch, frameStats) {
      let ent = oceanDynCpuCache.get(f);
      const missSh = needShadow && (!ent || !ent.shadow);
      const missAct = needActor && (!ent || !ent.actor);
      if (!missSh && !missAct) {
        if (ent) ent.lastUsedSeq = ++lruSeq;
        return ent || { frame: f, shadow: null, actor: null, bytes: 0, lastUsedSeq: ++lruSeq };
      }
      const ik = `g1CpuF:${f}:${missSh?1:0}:${missAct?1:0}`;
      if (inFlightDecodes.has(ik)) return inFlightDecodes.get(ik);
      const p = (async () => {
        const sp = getOceanFrameSpecs(f);
        let shO = null, arO = null, azO = null;
        if (state.imgDecEnabled) {
          [shO, arO, azO] = await Promise.all([
            missSh ? acquirePixels(sp.seabedShadow, false, isPrefetch, frameStats, true) : Promise.resolve(null),
            missAct ? acquirePixels(sp.actorRgba, true, isPrefetch, frameStats, false) : Promise.resolve(null),
            missAct ? acquirePixels(sp.actorRg16, false, isPrefetch, frameStats, true) : Promise.resolve(null),
          ]);
        } else {
          const [shBm, aRBm, aZBm] = await Promise.all([
            missSh ? acquireBitmap(sp.seabedShadow, false, isPrefetch, frameStats) : Promise.resolve(null),
            missAct ? acquireBitmap(sp.actorRgba, true, isPrefetch, frameStats) : Promise.resolve(null),
            missAct ? acquireBitmap(sp.actorRg16, false, isPrefetch, frameStats) : Promise.resolve(null),
          ]);
          shO = shBm ? extractPixelsFromBitmap(shBm, false) : null;
          arO = aRBm ? extractPixelsFromBitmap(aRBm, true) : null;
          azO = aZBm ? extractPixelsFromBitmap(aZBm, false) : null;
          if (shBm) shBm.close();
          if (aRBm) aRBm.close();
          if (aZBm) aZBm.close();
        }
        ent = oceanDynCpuCache.get(f) || { frame: f, shadow: null, actor: null, bytes: 0, lastUsedSeq: ++lruSeq };
        if (shO) {
          const n = shO.w * shO.h;
          const a1 = new Uint8Array(n);
          const chOff = shO.isBgr ? 2 : 0;
          const src = shO.data;
          for (let i = 0; i < n; i++) a1[i] = src[(i << 2) + chOff];
          ent.shadow = { w: shO.w, h: shO.h, roi: sp.shadowRoi, data: a1, bytes: a1.byteLength };
        }
        if (arO && azO) {
          const dec = decodeOceanActor(azO.data, !!azO.isBgr, arO.data, azO.w, azO.h);
          ent.actor = {
            w: arO.w, h: arO.h, roi: sp.actorRoi, rgba: arO.data,
            z: dec.z, id: dec.id, zEff: dec.zEff,
            bytes: arO.data.byteLength + dec.z.byteLength + dec.id.byteLength + dec.zEff.byteLength,
          };
        }
        ent.bytes = (ent.shadow ? ent.shadow.bytes : 0) + (ent.actor ? ent.actor.bytes : 0);
        ent.lastUsedSeq = ++lruSeq;
        oceanDynCpuCache.set(f, ent);
        updateMemoryTelemetry();
        return ent;
      })();
      inFlightDecodes.set(ik, p);
      try { return await p; } finally { inFlightDecodes.delete(ik); }
    }

    async function getOceanFrameGpu(f, needShadow, needActor, isPrefetch, frameStats) {
      let ent = oceanDynGpuCache.get(f);
      const missSh = needShadow && (!ent || !ent.shadow);
      const missAct = needActor && (!ent || !ent.actorRgba || !ent.actorRg16);
      if (!missSh && !missAct) {
        if (ent) ent.lastUsedSeq = ++lruSeq;
        return ent || { frame: f, shadow: null, actorRgba: null, actorRg16: null, bytes: 0, lastUsedSeq: ++lruSeq };
      }
      const ik = `g1GpuF:${f}:${missSh?1:0}:${missAct?1:0}`;
      if (inFlightDecodes.has(ik)) return inFlightDecodes.get(ik);
      const p = (async () => {
        const sp = getOceanFrameSpecs(f);
        const [shBm, aRBm, aZBm] = await Promise.all([
          missSh ? acquireBitmap(sp.seabedShadow, false, isPrefetch, frameStats) : Promise.resolve(null),
          missAct ? acquireBitmap(sp.actorRgba, true, isPrefetch, frameStats) : Promise.resolve(null),
          missAct ? acquireBitmap(sp.actorRg16, false, isPrefetch, frameStats) : Promise.resolve(null),
        ]);
        ent = oceanDynGpuCache.get(f) || { frame: f, shadow: null, actorRgba: null, actorRg16: null, bytes: 0, lastUsedSeq: ++lruSeq };
        if (shBm) { ent.shadow = uploadBitmapToGlTex(shBm, frameStats, false); shBm.close(); }
        if (aRBm) { ent.actorRgba = uploadBitmapToGlTex(aRBm, frameStats, false); aRBm.close(); }
        if (aZBm) { ent.actorRg16 = uploadBitmapToGlTex(aZBm, frameStats, false); aZBm.close(); }
        ent.bytes = (ent.shadow ? ent.shadow.bytes : 0) + (ent.actorRgba ? ent.actorRgba.bytes : 0) + (ent.actorRg16 ? ent.actorRg16.bytes : 0);
        ent.lastUsedSeq = ++lruSeq;
        oceanDynGpuCache.set(f, ent);
        updateMemoryTelemetry();
        return ent;
      })();
      inFlightDecodes.set(ik, p);
      try { return await p; } finally { inFlightDecodes.delete(ik); }
    }

    // =========================================================================
    // BOUNDED EVICTION & EXPLICIT SHELTER + L4/E8 + DUAL-ECOSYSTEM RECLAMATION
    // =========================================================================
    function isEntryInWindow(entry) {
      if (state.ecosystem !== "land") return false;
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
      const backWin = state.scheduleMode === "C" ? 3 : 2;
      const aheadWin = state.scheduleMode === "C" ? 5 : Math.max(2, lookaheadFrames);
      for (const [k, v] of dynCpuCache.entries()) {
        if (v.pinned || isEntryInWindow(v)) continue;
        telemetry.cpuEvictionCount += 1;
        telemetry.cpuEvictedBytesTotal += v.bytes;
        if (v.cam === "Cam_M4_Shelter") telemetry.shelterReclaimedBytesTotal += v.bytes;
        dynCpuCache.delete(k);
      }
      for (const [lf, v] of l4DynCpuCache.entries()) {
        const keep = state.ecosystem === "land" && state.camera === "Cam_L4_Warehouse" && lf >= state.l4Frame - backWin && lf <= state.l4Frame + aheadWin;
        if (keep) continue;
        telemetry.cpuEvictionCount += 1;
        telemetry.cpuEvictedBytesTotal += v.bytes;
        telemetry.l4ReclaimedBytesTotal += v.bytes;
        l4DynCpuCache.delete(lf);
      }
      for (const [gf, v] of oceanDynCpuCache.entries()) {
        const keep = state.ecosystem === "ocean" && gf >= state.oceanFrame - backWin && gf <= state.oceanFrame + aheadWin;
        if (keep) continue;
        telemetry.cpuEvictionCount += 1;
        telemetry.cpuEvictedBytesTotal += v.bytes;
        telemetry.oceanReclaimedBytesTotal += v.bytes;
        oceanDynCpuCache.delete(gf);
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
        for (const [lf, v] of l4DynGpuCache.entries()) {
          const keep = state.ecosystem === "land" && state.camera === "Cam_L4_Warehouse" && lf >= state.l4Frame - backWin && lf <= state.l4Frame + aheadWin;
          if (keep) continue;
          if (v.shadow) gl.deleteTexture(v.shadow.tex);
          if (v.actorARgba) gl.deleteTexture(v.actorARgba.tex);
          if (v.actorARg16) gl.deleteTexture(v.actorARg16.tex);
          if (v.actorBRgba) gl.deleteTexture(v.actorBRgba.tex);
          if (v.actorBRg16) gl.deleteTexture(v.actorBRg16.tex);
          telemetry.gpuEvictionCount += 1;
          telemetry.gpuEvictedBytesTotal += v.bytes;
          telemetry.l4ReclaimedBytesTotal += v.bytes;
          l4DynGpuCache.delete(lf);
        }
        for (const [gf, v] of oceanDynGpuCache.entries()) {
          const keep = state.ecosystem === "ocean" && gf >= state.oceanFrame - backWin && gf <= state.oceanFrame + aheadWin;
          if (keep) continue;
          if (v.shadow) gl.deleteTexture(v.shadow.tex);
          if (v.actorRgba) gl.deleteTexture(v.actorRgba.tex);
          if (v.actorRg16) gl.deleteTexture(v.actorRg16.tex);
          telemetry.gpuEvictionCount += 1;
          telemetry.gpuEvictedBytesTotal += v.bytes;
          telemetry.oceanReclaimedBytesTotal += v.bytes;
          oceanDynGpuCache.delete(gf);
        }
      }
      updateMemoryTelemetry();
    }

    function releaseShelterCache() {
      let reclaimed = 0;
      if (staticCpuCache.has("Cam_M4_Shelter")) {
        const v = staticCpuCache.get("Cam_M4_Shelter");
        reclaimed += v.bytes + (v.compBytes || 0);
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
          if (v.compTex) gl.deleteTexture(v.compTex.tex);
          reclaimed += v.bytes + (v.compBytes || 0);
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
          ent.raw = null;
          asyncBitmapCache.delete(k);
        }
      }
      telemetry.shelterReclaimedBytesTotal += reclaimed;
      updateMemoryTelemetry();
      if (onHudUpdate) onHudUpdate();
      return reclaimed;
    }

    // Strict L4 + E8-L4 full reclamation: frees Tier A/B + bronze plate + W5 mask + GPU textures -> strictly 0 B!
    // Never touches outdoor dryTimeMin / w4Age / w4Maint / role2Enabled!
    function releaseL4Cache() {
      let reclaimed = 0;
      if (l4StaticCpu) {
        reclaimed += l4StaticCpu.bytes;
        l4StaticCpu = null;
      }
      for (const [lf, v] of l4DynCpuCache.entries()) {
        reclaimed += v.bytes;
        telemetry.cpuEvictionCount += 1;
        telemetry.cpuEvictedBytesTotal += v.bytes;
        l4DynCpuCache.delete(lf);
      }
      if (gl) {
        if (l4StaticGpu) {
          gl.deleteTexture(l4StaticGpu.plate.tex);
          gl.deleteTexture(l4StaticGpu.statRg16.tex);
          gl.deleteTexture(l4StaticGpu.floorRecv.tex);
          if (l4StaticGpu.bronzePlate) gl.deleteTexture(l4StaticGpu.bronzePlate.tex);
          if (l4StaticGpu.w5Mask) gl.deleteTexture(l4StaticGpu.w5Mask.tex);
          reclaimed += l4StaticGpu.bytes;
          l4StaticGpu = null;
        }
        for (const [lf, v] of l4DynGpuCache.entries()) {
          if (v.shadow) gl.deleteTexture(v.shadow.tex);
          if (v.actorARgba) gl.deleteTexture(v.actorARgba.tex);
          if (v.actorARg16) gl.deleteTexture(v.actorARg16.tex);
          if (v.actorBRgba) gl.deleteTexture(v.actorBRgba.tex);
          if (v.actorBRg16) gl.deleteTexture(v.actorBRg16.tex);
          reclaimed += v.bytes;
          telemetry.gpuEvictionCount += 1;
          telemetry.gpuEvictedBytesTotal += v.bytes;
          l4DynGpuCache.delete(lf);
        }
      }
      for (const [k, ent] of asyncBitmapCache.entries()) {
        if (ent.cam === "Cam_L4_Warehouse") {
          ent.cancelled = true;
          if (ent.bm) { try { ent.bm.close(); } catch (_) {} ent.bm = null; }
          ent.raw = null;
          asyncBitmapCache.delete(k);
        }
      }
      if (state.camera === "Cam_L4_Warehouse") {
        dirtyCanvasKey = null;
        glDirtyKey = null;
      }
      telemetry.l4ReclaimedBytesTotal += reclaimed;
      updateMemoryTelemetry();
      if (onHudUpdate) onHudUpdate();
      return reclaimed;
    }

    // M7 Goal 3: Strict Dual-Ecosystem Cache Reclamation (frees ALL CPU/VRAM of non-active ecosystem -> 0 B!)
    // Preserves outdoor clocks (dryTimeMin / w4Age / w4Maint / role2Enabled) and event counters!
    function releaseOceanCache() {
      let reclaimed = 0;
      if (oceanStaticCpu) {
        reclaimed += oceanStaticCpu.bytes;
        oceanStaticCpu = null;
      }
      for (const [gf, v] of oceanDynCpuCache.entries()) {
        reclaimed += v.bytes;
        telemetry.cpuEvictionCount += 1;
        telemetry.cpuEvictedBytesTotal += v.bytes;
        oceanDynCpuCache.delete(gf);
      }
      if (gl) {
        if (oceanStaticGpu) {
          gl.deleteTexture(oceanStaticGpu.plate.tex);
          gl.deleteTexture(oceanStaticGpu.statRg16.tex);
          reclaimed += oceanStaticGpu.bytes;
          oceanStaticGpu = null;
        }
        for (const [gf, v] of oceanDynGpuCache.entries()) {
          if (v.shadow) gl.deleteTexture(v.shadow.tex);
          if (v.actorRgba) gl.deleteTexture(v.actorRgba.tex);
          if (v.actorRg16) gl.deleteTexture(v.actorRg16.tex);
          reclaimed += v.bytes;
          telemetry.gpuEvictionCount += 1;
          telemetry.gpuEvictedBytesTotal += v.bytes;
          oceanDynGpuCache.delete(gf);
        }
      }
      for (const [k, ent] of asyncBitmapCache.entries()) {
        if (ent.cam === "Cam_G1_OceanHarbor") {
          ent.cancelled = true;
          if (ent.bm) { try { ent.bm.close(); } catch (_) {} ent.bm = null; }
          ent.raw = null;
          asyncBitmapCache.delete(k);
        }
      }
      if (state.ecosystem === "ocean") {
        dirtyCanvasKey = null;
        glDirtyKey = null;
      }
      telemetry.oceanReclaimedBytesTotal += reclaimed;
      updateMemoryTelemetry();
      if (onHudUpdate) onHudUpdate();
      return reclaimed;
    }

    function releaseLandCache() {
      let reclaimed = 0;
      reclaimed += releaseL4Cache();
      reclaimed += releaseShelterCache();
      for (const v of staticCpuCache.values()) reclaimed += v.bytes + (v.compBytes || 0);
      for (const v of dynCpuCache.values()) { reclaimed += v.bytes; telemetry.cpuEvictionCount += 1; telemetry.cpuEvictedBytesTotal += v.bytes; }
      for (const v of wetnessCpuCache.values()) reclaimed += v.bytes;
      for (const v of w4CpuCache.values()) reclaimed += v.bytes;
      for (const v of packBufferCache.values()) reclaimed += v.bytes;
      for (const v of e7PackBufferCache.values()) reclaimed += v.bytes;
      for (const v of sharedEndPoseSlices.values()) reclaimed += v.byteLength;
      staticCpuCache.clear(); dynCpuCache.clear(); wetnessCpuCache.clear(); w4CpuCache.clear();
      packBufferCache.clear(); e7PackBufferCache.clear(); sharedEndPoseSlices.clear();
      if (gl) {
        for (const v of staticGpuCache.values()) {
          gl.deleteTexture(v.plate.tex); gl.deleteTexture(v.statRg16.tex);
          if (v.staticMasks) gl.deleteTexture(v.staticMasks.tex);
          if (v.shipRgba) gl.deleteTexture(v.shipRgba.tex);
          if (v.shipRg16) gl.deleteTexture(v.shipRg16.tex);
          if (v.compTex) gl.deleteTexture(v.compTex.tex);
          reclaimed += v.bytes + (v.compBytes || 0);
        }
        for (const v of dynGpuCache.values()) { gl.deleteTexture(v.tex); reclaimed += v.bytes; telemetry.gpuEvictionCount += 1; telemetry.gpuEvictedBytesTotal += v.bytes; }
        for (const v of wetnessGpuCache.values()) { gl.deleteTexture(v.tex); reclaimed += v.bytes; }
        for (const v of w4GpuCache.values()) {
          gl.deleteTexture(v.bridge.tex); gl.deleteTexture(v.waterline.tex);
          if (v.writable) gl.deleteTexture(v.writable.tex);
          reclaimed += v.bytes;
        }
      }
      staticGpuCache.clear(); dynGpuCache.clear(); wetnessGpuCache.clear(); w4GpuCache.clear();
      for (const [k, ent] of asyncBitmapCache.entries()) {
        if (ent.cam !== "Cam_G1_OceanHarbor") {
          ent.cancelled = true;
          if (ent.bm) { try { ent.bm.close(); } catch (_) {} ent.bm = null; }
          ent.raw = null;
          asyncBitmapCache.delete(k);
        }
      }
      if (state.ecosystem === "land") {
        dirtyCanvasKey = null;
        glDirtyKey = null;
      }
      telemetry.landReclaimedBytesTotal += reclaimed;
      updateMemoryTelemetry();
      if (onHudUpdate) onHudUpdate();
      return reclaimed;
    }

    function releaseEcosystemCache(targetEco) {
      const eco = targetEco || (state.ecosystem === "ocean" ? "land" : "ocean");
      if (eco === "ocean") return releaseOceanCache();
      if (eco === "land") return releaseLandCache();
      return releaseOceanCache() + releaseLandCache();
    }

    // =========================================================================
    // SHALLOW LOOKAHEAD SCHEDULER (Zero-Download Shelter / W4 / Role2 / L4 / G1 Guards!)
    // =========================================================================
    function scheduleOceanLookahead(curF, epoch) {
      if (state.scheduleMode === "C" || !prefetchEnabledParam || !state.gateAllowed || state.ecosystem !== "ocean") return;
      const L = state.layers;
      const actorOn = L.oceanActor !== false && (L.worker || L.crate);
      const dir = state.lastDirection >= 0 ? 1 : -1;
      const minF = dir > 0 ? curF : (curF - lookaheadFrames);
      const maxF = dir > 0 ? (curF + lookaheadFrames) : curF;
      closeAndCancelAsyncBitmaps(epoch, "Cam_G1_OceanHarbor", minF, maxF, null);
      const isGl = state.renderer === "webgl2";
      for (let d = 1; d <= lookaheadFrames; d++) {
        const tf = curF + dir * d;
        if (tf < G1_MIN || tf > G1_MAX) continue;
        const cached = isGl ? oceanDynGpuCache.get(tf) : oceanDynCpuCache.get(tf);
        const sp = getOceanFrameSpecs(tf);
        if (L.shadow && !(cached && cached.shadow)) startBitmapLookahead(sp.seabedShadow, false, "Cam_G1_OceanHarbor", tf, epoch, true);
        if (actorOn) {
          const hasAct = isGl ? (cached && cached.actorRgba && cached.actorRg16) : (cached && cached.actor);
          if (!hasAct) {
            startBitmapLookahead(sp.actorRgba, true, "Cam_G1_OceanHarbor", tf, epoch, false);
            startBitmapLookahead(sp.actorRg16, false, "Cam_G1_OceanHarbor", tf, epoch, true);
          }
        }
      }
    }

    function scheduleL4Lookahead(curF, epoch) {
      if (state.scheduleMode === "C" || !prefetchEnabledParam || !state.gateAllowed || state.ecosystem !== "land" || state.camera !== "Cam_L4_Warehouse") return;
      const L = state.layers;
      const actorOn = L.l4Actor !== false && (L.worker || L.crate);
      const tier = state.l4LodTier === "B" ? "B" : "A";
      const dir = state.lastDirection >= 0 ? 1 : -1;
      const minF = dir > 0 ? curF : (curF - lookaheadFrames);
      const maxF = dir > 0 ? (curF + lookaheadFrames) : curF;
      closeAndCancelAsyncBitmaps(epoch, "Cam_L4_Warehouse", minF, maxF, null);
      const isGl = state.renderer === "webgl2";
      for (let d = 1; d <= lookaheadFrames; d++) {
        const tf = curF + dir * d;
        if (tf < L4_MIN || tf > L4_MAX) continue;
        const cached = isGl ? l4DynGpuCache.get(tf) : l4DynCpuCache.get(tf);
        const sp = getL4FrameSpecs(tf, tier);
        if (L.shadow && !(cached && cached.shadow)) startBitmapLookahead(sp.floorShadow, true, "Cam_L4_Warehouse", tf, epoch, false);
        if (actorOn) {
          const hasAct = isGl
            ? (tier === "B" ? (cached && cached.actorBRgba && cached.actorBRg16) : (cached && cached.actorARgba && cached.actorARg16))
            : (tier === "B" ? (cached && cached.actorB) : (cached && cached.actorA));
          if (!hasAct) {
            startBitmapLookahead(sp.actorRgba, true, "Cam_L4_Warehouse", tf, epoch, false);
            startBitmapLookahead(sp.actorRg16, false, "Cam_L4_Warehouse", tf, epoch, true);
          }
        }
      }
    }

    function scheduleShallowLookahead(curCam, curF, epoch, isSequential) {
      if (state.scheduleMode === "C" || !prefetchEnabledParam || !state.gateAllowed) return;
      if (curCam === "Cam_L4_Warehouse") {
        scheduleL4Lookahead(state.l4Frame, epoch);
        return;
      }
      const L = state.layers;
      const dir = state.lastDirection >= 0 ? 1 : -1;
      const minF = dir > 0 ? curF : (curF - lookaheadFrames);
      const maxF = dir > 0 ? (curF + lookaheadFrames) : curF;

      let keepStaticCam = null;
      if (!state.manualCamera) {
        const nextCut = CFG.cuts[state.cutId];
        if (nextCut && !nextCut.isL4Sequence) {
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
        const targetCam = (state.manualCamera || state.cutId === "L3_to_L4") ? curCam : getCutCamera(state.cutId, tf);
        if (targetCam === "Cam_L4_Warehouse") continue;
        if (targetCam === "Cam_M4_Shelter" && !isShelterAllowedAt(tf)) continue;
        const isGl = state.renderer === "webgl2";
        const hasKey = (k) => isGl ? dynGpuCache.has("gpu:" + k) : dynCpuCache.has(k);

        if (targetCam === "Cam_M4_Shelter") {
          const sp = getShelterFrameSpecs(tf);
          if (L.water && L.ship && !hasKey(sp.water.key)) startBitmapLookahead(sp.water, true, targetCam, tf, epoch, false);
          if (L.shadow && !hasKey(sp.deck.key)) startBitmapLookahead(sp.deck, true, targetCam, tf, epoch, false);
          if (L.worker) {
            if (isGl) {
              if (!hasKey(sp.workerRgba.key)) startBitmapLookahead(sp.workerRgba, true, targetCam, tf, epoch, false);
              if (!hasKey(sp.workerRg16.key)) startBitmapLookahead(sp.workerRg16, false, targetCam, tf, epoch, true);
            } else if (!dynCpuCache.has(sp.workerRgba.key + "|" + sp.workerRg16.key)) {
              startBitmapLookahead(sp.workerRgba, true, targetCam, tf, epoch, false);
              startBitmapLookahead(sp.workerRg16, false, targetCam, tf, epoch, true);
            }
          }
          if (L.crate) {
            if (isGl) {
              if (!hasKey(sp.crateRgba.key)) startBitmapLookahead(sp.crateRgba, true, targetCam, tf, epoch, false);
              if (!hasKey(sp.crateRg16.key)) startBitmapLookahead(sp.crateRg16, false, targetCam, tf, epoch, true);
            } else if (!dynCpuCache.has(sp.crateRgba.key + "|" + sp.crateRg16.key)) {
              startBitmapLookahead(sp.crateRgba, true, targetCam, tf, epoch, false);
              startBitmapLookahead(sp.crateRg16, false, targetCam, tf, epoch, true);
            }
          }
          continue;
        }
        const refs = getM3FrameRefs(targetCam, tf);
        const mk = (rel) => ({ kind: "m3", key: "m3:" + rel, rel });
        const hasM3 = (rel) => isGl ? dynGpuCache.has("gpu:m3:" + rel) : dynCpuCache.has("m3:" + rel);
        if (L.shadow && !hasM3(refs.deck_alpha)) startBitmapLookahead(mk(refs.deck_alpha), false, targetCam, tf, epoch, true);
        if (L.water && L.ship && !hasM3(refs.water_rgba)) startBitmapLookahead(mk(refs.water_rgba), true, targetCam, tf, epoch, false);
        if (L.ship) {
          if (isGl) {
            if (!hasM3(refs.ship_rgba)) startBitmapLookahead(mk(refs.ship_rgba), true, targetCam, tf, epoch, false);
            if (!hasM3(refs.ship_rg16)) startBitmapLookahead(mk(refs.ship_rg16), false, targetCam, tf, epoch, true);
          } else if (!dynCpuCache.has("m3:" + refs.ship_rgba + "|m3:" + refs.ship_rg16)) {
            startBitmapLookahead(mk(refs.ship_rgba), true, targetCam, tf, epoch, false);
            startBitmapLookahead(mk(refs.ship_rg16), false, targetCam, tf, epoch, true);
          }
        }
        if (L.worker) {
          if (isGl) {
            if (!hasM3(refs.worker_rgba)) startBitmapLookahead(mk(refs.worker_rgba), true, targetCam, tf, epoch, false);
            if (!hasM3(refs.worker_rg16)) startBitmapLookahead(mk(refs.worker_rg16), false, targetCam, tf, epoch, true);
          } else if (!dynCpuCache.has("m3:" + refs.worker_rgba + "|m3:" + refs.worker_rg16)) {
            startBitmapLookahead(mk(refs.worker_rgba), true, targetCam, tf, epoch, false);
            startBitmapLookahead(mk(refs.worker_rg16), false, targetCam, tf, epoch, true);
          }
        }
        if (L.crate) {
          if (isGl) {
            if (!hasM3(refs.crate_rgba)) startBitmapLookahead(mk(refs.crate_rgba), true, targetCam, tf, epoch, false);
            if (!hasM3(refs.crate_rg16)) startBitmapLookahead(mk(refs.crate_rg16), false, targetCam, tf, epoch, true);
          } else if (!dynCpuCache.has("m3:" + refs.crate_rgba + "|m3:" + refs.crate_rg16)) {
            startBitmapLookahead(mk(refs.crate_rgba), true, targetCam, tf, epoch, false);
            startBitmapLookahead(mk(refs.crate_rg16), false, targetCam, tf, epoch, true);
          }
        }
        // Only prefetch E7 Role 2 when explicitly enabled!
        if (isRole2ActiveForCam(targetCam)) {
          const r2s = getRole2FrameSpecs(targetCam, tf);
          if (L.shadow && !hasKey(r2s.shadow.key)) startBitmapLookahead(r2s.shadow, false, targetCam, tf, epoch, true);
          if (isGl) {
            if (!hasKey(r2s.rgba.key)) startBitmapLookahead(r2s.rgba, true, targetCam, tf, epoch, false);
            if (!hasKey(r2s.rg16.key)) startBitmapLookahead(r2s.rg16, false, targetCam, tf, epoch, true);
          } else if (!dynCpuCache.has(r2s.rgba.key + "|" + r2s.rg16.key)) {
            startBitmapLookahead(r2s.rgba, true, targetCam, tf, epoch, false);
            startBitmapLookahead(r2s.rg16, false, targetCam, tf, epoch, true);
          }
        }
      }

      if (isSequential && keepStaticCam && keepStaticCam !== "Cam_M4_Shelter" && keepStaticCam !== "Cam_L4_Warehouse") {
        const cached = state.renderer === "webgl2" ? staticGpuCache.has(keepStaticCam) : staticCpuCache.has(keepStaticCam);
        if (!cached) {
          const cfg = IDX.staticInputs[keepStaticCam];
          for (const sr of [cfg.plate, cfg.staticRg16, cfg.receiverDeck, cfg.staticShadowMask, cfg.waterMask]) {
            startBitmapLookahead({ kind: "m3", key: "m3:" + sr, rel: sr }, false, keepStaticCam, -1, epoch, false);
          }
        }
      }
    }

    // =========================================================================
    // CANVAS2D COMPOSITOR (Dirty-Rect Active-ROI Mode D+ & Full-Frame Mode C)
    // =========================================================================
    function compositeCanvas2D(cam, camLayerKey, st, plateU8, plateLin, rois, L, deckObj, r2ShdObj, waterObj, actList, useDirtyRect) {
      const outU8 = scratchImgData.data;
      const linBuf = scratchLinBuf;
      const fullRedraw = !useDirtyRect || (dirtyCanvasKey !== camLayerKey) || !L.bg;

      if (fullRedraw) {
        if (L.bg) { linBuf.set(plateLin); outU8.set(plateU8); }
        else { linBuf.fill(0); outU8.fill(0); }
      } else {
        // Only deck/water modify linBuf; actors only write outU8 -> restore linBuf strictly on prevLinRect!
        const lx0 = prevLinRect[0], ly0 = prevLinRect[1], lx1 = prevLinRect[2], ly1 = prevLinRect[3];
        if (lx1 > lx0 && ly1 > ly0) {
          const cnt3 = (lx1 - lx0) * 3;
          for (let y = ly0; y < ly1; y++) {
            const o3 = (y * IMG_W + lx0) * 3;
            linBuf.set(plateLin.subarray(o3, o3 + cnt3), o3);
          }
        }
        // Restore outU8 strictly per active ROI (skips empty sky/gap between ship and Role 2!)
        for (let ri = 0; ri < prevDirtyRects.length; ri++) {
          const pr = prevDirtyRects[ri];
          const px0 = pr[0], py0 = pr[1], px1 = pr[2], py1 = pr[3];
          if (px1 <= px0 || py1 <= py0) continue;
          const cnt4 = (px1 - px0) * 4;
          for (let y = py0; y < py1; y++) {
            const o4 = (y * IMG_W + px0) * 4;
            outU8.set(plateU8.subarray(o4, o4 + cnt4), o4);
          }
        }
      }

      const toU8 = cam === "Cam_M4_Shelter" ? linToU8Exact : linToU8Lut4095;
      let cx0 = IMG_W, cy0 = IMG_H, cx1 = 0, cy1 = 0;
      let clx0 = IMG_W, cly0 = IMG_H, clx1 = 0, cly1 = 0;
      const curDirtyRects = [];
      const expandDirty = (r) => {
        if (!r || r[2] <= 0 || r[3] <= 0) return;
        const x0 = Math.max(0, r[0]), y0 = Math.max(0, r[1]);
        const x1 = Math.min(IMG_W, r[0] + r[2]), y1 = Math.min(IMG_H, r[1] + r[3]);
        if (x1 <= x0 || y1 <= y0) return;
        curDirtyRects.push([x0, y0, x1, y1]);
        if (x0 < cx0) cx0 = x0;
        if (y0 < cy0) cy0 = y0;
        if (x1 > cx1) cx1 = x1;
        if (y1 > cy1) cy1 = y1;
      };
      const expandLin = (r) => {
        if (!r || r[2] <= 0 || r[3] <= 0) return;
        const x0 = Math.max(0, r[0]), y0 = Math.max(0, r[1]);
        const x1 = Math.min(IMG_W, r[0] + r[2]), y1 = Math.min(IMG_H, r[1] + r[3]);
        if (x1 <= x0 || y1 <= y0) return;
        if (x0 < clx0) clx0 = x0;
        if (y0 < cly0) cly0 = y0;
        if (x1 > clx1) clx1 = x1;
        if (y1 > cly1) cly1 = y1;
      };

      if (cam === "Cam_M4_Shelter") {
        if (L.water && L.ship && waterObj) {
          const [wx0, wy0, wrw, wrh] = rois.water;
          expandDirty(rois.water); expandLin(rois.water);
          const wData = waterObj.data, ww = waterObj.w;
          for (let y = 0; y < wrh; y++) {
            const gyRow = (wy0 + y) * IMG_W + wx0, wRow = y * ww;
            for (let x = 0; x < wrw; x++) {
              const s4 = (wRow + x) << 2;
              const rawA = wData[s4 + 3];
              if (rawA === 0) continue;
              const a = rawA / 255, omA = 1 - a;
              const gi = gyRow + x, p3 = gi * 3, o4 = gi << 2;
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
          expandDirty(rois.deck); expandLin(rois.deck);
          const dData = deckObj.data, dw = deckObj.w;
          for (let y = 0; y < drh; y++) {
            const gyRow = (dy0 + y) * IMG_W + dx0, dRow = y * dw;
            for (let x = 0; x < drw; x++) {
              const s4 = (dRow + x) << 2;
              const rawA = dData[s4 + 3];
              if (rawA === 0) continue;
              const a = rawA / 255, omA = 1 - a;
              const gi = gyRow + x, p3 = gi * 3, o4 = gi << 2;
              const nr = linBuf[p3] * omA + SRGB_TO_LIN[dData[s4]] * a;
              const ng = linBuf[p3 + 1] * omA + SRGB_TO_LIN[dData[s4 + 1]] * a;
              const nb = linBuf[p3 + 2] * omA + SRGB_TO_LIN[dData[s4 + 2]] * a;
              linBuf[p3] = nr; linBuf[p3 + 1] = ng; linBuf[p3 + 2] = nb;
              outU8[o4] = toU8(nr); outU8[o4 + 1] = toU8(ng); outU8[o4 + 2] = toU8(nb); outU8[o4 + 3] = 255;
            }
          }
        }
      } else {
        // Layer 1: T3 deck shadow with pixel-wise max(porter_T3, role2_T3) union!
        if (L.shadow && (deckObj || r2ShdObj)) {
          const [dx0, dy0, drw, drh] = rois.deck;
          expandDirty(rois.deck); expandLin(rois.deck);
          const dData = deckObj ? deckObj.data : null;
          const r2Data = r2ShdObj ? r2ShdObj.data : null;
          const dw = deckObj ? deckObj.w : r2ShdObj.w;
          const dAllow = st.deckAllowed;
          const isTint = st.cfg.deckMode === "m1_tint";
          const tint = st.cfg.deckTintLin || [0.30, 0.36, 0.42];
          const floor = st.cfg.shadowFloorLin || [0.022, 0.017, 0.012];
          const t0 = tint[0], t1 = tint[1], t2 = tint[2];
          const f0 = floor[0], f1 = floor[1], f2 = floor[2];
          for (let y = 0; y < drh; y++) {
            const gyRow = (dy0 + y) * IMG_W + dx0, dRow = y * dw;
            for (let x = 0; x < drw; x++) {
              const si = dRow + x;
              const a1 = dData ? dData[si] : 0;
              const a2 = r2Data ? r2Data[si] : 0;
              const rawA = a1 >= a2 ? a1 : a2;
              if (rawA === 0) continue;
              const gi = gyRow + x;
              if (!dAllow[gi]) continue;
              const a = rawA / 255, omA = 1 - a;
              const p3 = gi * 3, o4 = gi << 2;
              const r = linBuf[p3], g = linBuf[p3 + 1], b = linBuf[p3 + 2];
              const nr = isTint ? (r * omA + r * t0 * a) : (r * omA + f0 * a);
              const ng = isTint ? (g * omA + g * t1 * a) : (g * omA + f1 * a);
              const nb = isTint ? (b * omA + b * t2 * a) : (b * omA + f2 * a);
              linBuf[p3] = nr; linBuf[p3 + 1] = ng; linBuf[p3 + 2] = nb;
              outU8[o4] = toU8(nr); outU8[o4 + 1] = toU8(ng); outU8[o4 + 2] = toU8(nb); outU8[o4 + 3] = 255;
            }
          }
        }
        // Layer 2: Dynamic water V2
        if (L.water && L.ship && waterObj) {
          const [wx0, wy0, wrw, wrh] = rois.water;
          expandDirty(rois.water); expandLin(rois.water);
          const wData = waterObj.data, ww = waterObj.w, wAllow = st.waterAllowed;
          for (let y = 0; y < wrh; y++) {
            const gyRow = (wy0 + y) * IMG_W + wx0, wRow = y * ww;
            for (let x = 0; x < wrw; x++) {
              const s4 = (wRow + x) << 2;
              const rawA = wData[s4 + 3];
              if (rawA === 0) continue;
              const gi = gyRow + x;
              if (!wAllow[gi]) continue;
              const a = rawA / 255, omA = 1 - a;
              const p3 = gi * 3, o4 = gi << 2;
              const nr = linBuf[p3] * omA + SRGB_TO_LIN[wData[s4]] * a;
              const ng = linBuf[p3 + 1] * omA + SRGB_TO_LIN[wData[s4 + 1]] * a;
              const nb = linBuf[p3 + 2] * omA + SRGB_TO_LIN[wData[s4 + 2]] * a;
              linBuf[p3] = nr; linBuf[p3 + 1] = ng; linBuf[p3 + 2] = nb;
              outU8[o4] = toU8(nr); outU8[o4 + 1] = toU8(ng); outU8[o4 + 2] = toU8(nb); outU8[o4 + 3] = 255;
            }
          }
        }
      }

      // Layer 3: 4-Actor True Depth Sorting (zero-allocation 4-slot network + disjoint per-row X-span union!)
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
        // Pre-allocated tiny buffers for <=4 per-row actor intervals (avoids scanning empty gaps & sorting single-actor spans!)
        const segX0 = new Int32Array(4);
        const segX1 = new Int32Array(4);
        const rowActIdx = new Int32Array(4);
        const spanActIdx = new Int32Array(4);
        for (let gy = uy0; gy < uy1; gy++) {
          let m = 0;
          for (let k = 0; k < nAct; k++) {
            const r = actList[k].roi;
            if (gy >= r[1] && gy < r[1] + r[3]) {
              const ax0 = Math.max(ux0, r[0]);
              const ax1 = Math.min(ux1, r[0] + r[2]);
              if (ax1 > ax0) {
                segX0[m] = ax0;
                segX1[m] = ax1;
                rowActIdx[m] = k;
                m += 1;
              }
            }
          }
          if (m === 0) continue;
          // Insertion sort <= 4 segments by segX0
          for (let i = 1; i < m; i++) {
            const vx0 = segX0[i], vx1 = segX1[i];
            let j = i - 1;
            while (j >= 0 && segX0[j] > vx0) {
              segX0[j + 1] = segX0[j];
              segX1[j + 1] = segX1[j];
              j -= 1;
            }
            segX0[j + 1] = vx0;
            segX1[j + 1] = vx1;
          }
          // Merge overlapping segments into disjoint spans in-place
          let nSpan = 0;
          for (let i = 0; i < m; i++) {
            if (nSpan === 0 || segX0[i] > segX1[nSpan - 1]) {
              segX0[nSpan] = segX0[i];
              segX1[nSpan] = segX1[i];
              nSpan += 1;
            } else if (segX1[i] > segX1[nSpan - 1]) {
              segX1[nSpan - 1] = segX1[i];
            }
          }
          const gRow = gy * IMG_W;
          for (let sp = 0; sp < nSpan; sp++) {
            const xStart = segX0[sp], xEnd = segX1[sp];
            let sm = 0;
            for (let ri = 0; ri < m; ri++) {
              const idx = rowActIdx[ri];
              const r = actList[idx].roi;
              if (r[0] < xEnd && r[0] + r[2] > xStart) spanActIdx[sm++] = idx;
            }
            if (sm === 1) {
              // Ultra-fast single-actor span (100% of Role 2 & majority of Ship rows, 0 LSB bit-exact!)
              const A = actList[spanActIdx[0]];
              const aRgba = A.rgba, aZ = A.z;
              const aOff = (gy - A.roi[1]) * A.w - A.roi[0];
              for (let gx = xStart; gx < xEnd; gx++) {
                const si = aOff + gx, s4 = si * 4;
                const al = aRgba[s4 + 3];
                if (al === 0) continue;
                const gi = gRow + gx;
                if (aZ[si] <= statZ[gi] + ZTOL) {
                  const af = al / 255, tr = 1 - af;
                  const p3 = gi * 3, o4 = gi * 4;
                  outU8[o4] = toU8(af * SRGB_TO_LIN[aRgba[s4]] + tr * linBuf[p3]);
                  outU8[o4 + 1] = toU8(af * SRGB_TO_LIN[aRgba[s4 + 1]] + tr * linBuf[p3 + 1]);
                  outU8[o4 + 2] = toU8(af * SRGB_TO_LIN[aRgba[s4 + 2]] + tr * linBuf[p3 + 2]);
                  outU8[o4 + 3] = 255;
                }
              }
              continue;
            }
            for (let gx = xStart; gx < xEnd; gx++) {
              const gi = gRow + gx;
              const szTol = statZ[gi] + ZTOL;
              let cnt = 0;
              let k0 = 0, a0 = 0, r0 = 0, g0 = 0, b0 = 0;
              let k1 = 0, a1 = 0, r1 = 0, g1 = 0, b1 = 0;
              let k2 = 0, a2 = 0, r2 = 0, g2 = 0, b2 = 0;
              let k3 = 0, a3 = 0, r3 = 0, g3 = 0, b3 = 0;
              for (let ri = 0; ri < sm; ri++) {
                const A = actList[spanActIdx[ri]];
                const rx = gx - A.roi[0];
                if (rx < 0 || rx >= A.roi[2]) continue;
                const ry = gy - A.roi[1];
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
                  else if (cnt === 2) { k2 = key; a2 = af; r2 = rf; g2 = gf; b2 = bf; cnt = 3; }
                  else { k3 = key; a3 = af; r3 = rf; g3 = gf; b3 = bf; cnt = 4; }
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
              } else if (cnt === 3) {
                let t;
                if (k1 < k0) { t=k0;k0=k1;k1=t; t=a0;a0=a1;a1=t; t=r0;r0=r1;r1=t; t=g0;g0=g1;g1=t; t=b0;b0=b1;b1=t; }
                if (k2 < k1) { t=k1;k1=k2;k2=t; t=a1;a1=a2;a2=t; t=r1;r1=r2;r2=t; t=g1;g1=g2;g2=t; t=b1;b1=b2;b2=t; }
                if (k1 < k0) { t=k0;k0=k1;k1=t; t=a0;a0=a1;a1=t; t=r0;r0=r1;r1=t; t=g0;g0=g1;g1=t; t=b0;b0=b1;b1=t; }
                fgR = a0 * r0; fgG = a0 * g0; fgB = a0 * b0; trans = 1 - a0;
                const w1 = trans * a1;
                fgR += w1 * r1; fgG += w1 * g1; fgB += w1 * b1; trans *= (1 - a1);
                const w2 = trans * a2;
                fgR += w2 * r2; fgG += w2 * g2; fgB += w2 * b2; trans *= (1 - a2);
              } else {
                let t;
                if (k1 < k0) { t=k0;k0=k1;k1=t; t=a0;a0=a1;a1=t; t=r0;r0=r1;r1=t; t=g0;g0=g1;g1=t; t=b0;b0=b1;b1=t; }
                if (k3 < k2) { t=k2;k2=k3;k3=t; t=a2;a2=a3;a3=t; t=r2;r2=r3;r3=t; t=g2;g2=g3;g3=t; t=b2;b2=b3;b3=t; }
                if (k2 < k0) { t=k0;k0=k2;k2=t; t=a0;a0=a2;a2=t; t=r0;r0=r2;r2=t; t=g0;g0=g2;g2=t; t=b0;b0=b2;b2=t; }
                if (k3 < k1) { t=k1;k1=k3;k3=t; t=a1;a1=a3;a3=t; t=r1;r1=r3;r3=t; t=g1;g1=g3;g3=t; t=b1;b1=b3;b3=t; }
                if (k2 < k1) { t=k1;k1=k2;k2=t; t=a1;a1=a2;a2=t; t=r1;r1=r2;r2=t; t=g1;g1=g2;g2=t; t=b1;b1=b2;b2=t; }
                fgR = a0 * r0; fgG = a0 * g0; fgB = a0 * b0; trans = 1 - a0;
                const w1 = trans * a1; fgR += w1 * r1; fgG += w1 * g1; fgB += w1 * b1; trans *= (1 - a1);
                const w2 = trans * a2; fgR += w2 * r2; fgG += w2 * g2; fgB += w2 * b2; trans *= (1 - a2);
                const w3 = trans * a3; fgR += w3 * r3; fgG += w3 * g3; fgB += w3 * b3; trans *= (1 - a3);
              }
              const p3 = gi * 3, o4 = gi * 4;
              outU8[o4] = toU8(fgR + trans * linBuf[p3]);
              outU8[o4 + 1] = toU8(fgG + trans * linBuf[p3 + 1]);
              outU8[o4 + 2] = toU8(fgB + trans * linBuf[p3 + 2]);
              outU8[o4 + 3] = 255;
            }
          }
        }
      }

      cx0 = Math.max(0, cx0); cy0 = Math.max(0, cy0); cx1 = Math.min(IMG_W, cx1); cy1 = Math.min(IMG_H, cy1);
      clx0 = Math.max(0, clx0); cly0 = Math.max(0, cly0); clx1 = Math.min(IMG_W, clx1); cly1 = Math.min(IMG_H, cly1);
      const bx0 = fullRedraw ? 0 : Math.min(prevDirtyRect[0], cx0);
      const by0 = fullRedraw ? 0 : Math.min(prevDirtyRect[1], cy0);
      const bx1 = fullRedraw ? IMG_W : Math.max(prevDirtyRect[2], cx1);
      const by1 = fullRedraw ? IMG_H : Math.max(prevDirtyRect[3], cy1);
      dirtyCanvasKey = useDirtyRect ? camLayerKey : null;
      prevDirtyRect = [cx0, cy0, cx1, cy1];
      prevLinRect = [clx0, cly0, clx1, cly1];
      prevDirtyRects = curDirtyRects;

      const tPut0 = performance.now();
      if (bx1 > bx0 && by1 > by0) {
        ctx2d.putImageData(scratchImgData, 0, 0, bx0, by0, bx1 - bx0, by1 - by0);
      }
      return performance.now() - tPut0;
    }

    // =========================================================================
    // L4 WAREHOUSE + E8-L4 CLOSE-UP LOD & W5 BRONZE CANVAS2D COMPOSITOR (0 LSB!)
    // =========================================================================
    function compositeL4Canvas2D(stL4, plateU8, plateLin, fObj, lodTier, L, camLayerKey, useDirtyRect) {
      const outU8 = scratchImgData.data;
      const linBuf = scratchLinBuf;
      const fullRedraw = !useDirtyRect || (dirtyCanvasKey !== camLayerKey) || !L.bg;

      if (fullRedraw) {
        if (L.bg) { linBuf.set(plateLin); outU8.set(plateU8); }
        else { linBuf.fill(0); outU8.fill(0); }
      } else {
        // Only Layer 1 (shadow) writes linBuf; Layer 2 (actor) only writes outU8!
        const lx0 = prevLinRect[0], ly0 = prevLinRect[1], lx1 = prevLinRect[2], ly1 = prevLinRect[3];
        if (lx1 > lx0 && ly1 > ly0) {
          const cnt3 = (lx1 - lx0) * 3;
          for (let y = ly0; y < ly1; y++) {
            const o3 = (y * IMG_W + lx0) * 3;
            linBuf.set(plateLin.subarray(o3, o3 + cnt3), o3);
          }
        }
        for (let ri = 0; ri < prevDirtyRects.length; ri++) {
          const pr = prevDirtyRects[ri];
          const px0 = pr[0], py0 = pr[1], px1 = pr[2], py1 = pr[3];
          if (px1 <= px0 || py1 <= py0) continue;
          const cnt4 = (px1 - px0) * 4;
          for (let y = py0; y < py1; y++) {
            const o4 = (y * IMG_W + px0) * 4;
            outU8.set(plateU8.subarray(o4, o4 + cnt4), o4);
          }
        }
      }

      let cx0 = IMG_W, cy0 = IMG_H, cx1 = 0, cy1 = 0;
      let clx0 = IMG_W, cly0 = IMG_H, clx1 = 0, cly1 = 0;
      const curDirtyRects = [];
      const addRect = (x0, y0, x1, y1, isLin) => {
        const rx0 = Math.max(0, x0), ry0 = Math.max(0, y0);
        const rx1 = Math.min(IMG_W, x1), ry1 = Math.min(IMG_H, y1);
        if (rx1 <= rx0 || ry1 <= ry0) return;
        curDirtyRects.push([rx0, ry0, rx1, ry1]);
        if (rx0 < cx0) cx0 = rx0;
        if (ry0 < cy0) cy0 = ry0;
        if (rx1 > cx1) cx1 = rx1;
        if (ry1 > cy1) cy1 = ry1;
        if (isLin) {
          if (rx0 < clx0) clx0 = rx0;
          if (ry0 < cly0) cly0 = ry0;
          if (rx1 > clx1) clx1 = rx1;
          if (ry1 > cly1) cly1 = ry1;
        }
      };

      const shRoi = L4_CFG.shadowRoi;
      const actRoi = L4_CFG.actorRoi;
      const actorOn = L.l4Actor !== false && (L.worker || L.crate);
      const actObj = fObj ? (lodTier === "B" ? fObj.actorB : fObj.actorA) : null;

      // Layer 1: Floor + bench differential shadow strictly guarded by recvAllow (ID in {21, 41, 45})
      if (L.shadow && fObj && fObj.shadow) {
        const [sx0, sy0] = shRoi;
        const sb = fObj.shadow.bbox;
        const bx0 = sb[0], by0 = sb[1], bx1 = sb[2], by1 = sb[3];
        if (bx1 > bx0 && by1 > by0) {
          addRect(sx0 + bx0, sy0 + by0, sx0 + bx1, sy0 + by1, true);
          const sData = fObj.shadow.data, sW = fObj.shadow.w, rAllow = stL4.recvAllow;
          for (let y = by0; y < by1; y++) {
            const gyRow = (sy0 + y) * IMG_W + sx0, sRow = y * sW;
            for (let x = bx0; x < bx1; x++) {
              const s4 = (sRow + x) << 2;
              const rawA = sData[s4 + 3];
              if (rawA === 0) continue;
              const gi = gyRow + x;
              if (!rAllow[gi]) continue;
              const a = rawA / 255, omA = 1 - a;
              const p3 = gi * 3, o4 = gi << 2;
              const nr = linBuf[p3] * omA + SRGB_TO_LIN[sData[s4]] * a;
              const ng = linBuf[p3 + 1] * omA + SRGB_TO_LIN[sData[s4 + 1]] * a;
              const nb = linBuf[p3 + 2] * omA + SRGB_TO_LIN[sData[s4 + 2]] * a;
              linBuf[p3] = nr; linBuf[p3 + 1] = ng; linBuf[p3 + 2] = nb;
              outU8[o4] = linToU8Exact(nr); outU8[o4 + 1] = linToU8Exact(ng); outU8[o4 + 2] = linToU8Exact(nb); outU8[o4 + 3] = 255;
            }
          }
        }
      }

      // Layer 2: Porter + Crate actor (Tier A or E8 Tier B) with exact 0-AA RG16+ID occlusion (eps=0.015m)
      let id43Occ = 0;
      if (actorOn && actObj) {
        const [ax0, ay0] = actRoi;
        const ab = actObj.bbox;
        const bx0 = ab[0], by0 = ab[1], bx1 = ab[2], by1 = ab[3];
        if (bx1 > bx0 && by1 > by0) {
          addRect(ax0 + bx0, ay0 + by0, ax0 + bx1, ay0 + by1, false);
          const aRgba = actObj.rgba, aZ = actObj.z, aId = actObj.id, aZEff = actObj.zEff, aW = actObj.w;
          const px0 = actObj.px0, py0 = actObj.py0, pw = actObj.pw;
          const statZ = stL4.statZ, statId = stL4.statId;
          for (let y = by0; y < by1; y++) {
            const gyRow = (ay0 + y) * IMG_W + ax0, aRow = y * aW, dRow = (y - py0) * pw - px0;
            for (let x = bx0; x < bx1; x++) {
              const s4 = (aRow + x) << 2;
              const rawA = aRgba[s4 + 3];
              if (rawA === 0) continue;
              const li = dRow + x;
              const gi = gyRow + x;
              const sz = statZ[gi];
              const a = rawA / 255;
              if (a > 0.02 && aId[li] > 0 && statId[gi] === 43 && sz < aZ[li] - L4_DEPTH_EPS) {
                id43Occ += 1;
              }
              if (aZEff[li] <= sz + L4_DEPTH_EPS) {
                const omA = 1 - a;
                const p3 = gi * 3, o4 = gi << 2;
                const nr = linBuf[p3] * omA + SRGB_TO_LIN[aRgba[s4]] * a;
                const ng = linBuf[p3 + 1] * omA + SRGB_TO_LIN[aRgba[s4 + 1]] * a;
                const nb = linBuf[p3 + 2] * omA + SRGB_TO_LIN[aRgba[s4 + 2]] * a;
                outU8[o4] = linToU8Exact(nr); outU8[o4 + 1] = linToU8Exact(ng); outU8[o4 + 2] = linToU8Exact(nb); outU8[o4 + 3] = 255;
              }
            }
          }
        }
      }
      state.lastL4Id43OccludedPx = id43Occ;

      cx0 = Math.max(0, cx0); cy0 = Math.max(0, cy0); cx1 = Math.min(IMG_W, cx1); cy1 = Math.min(IMG_H, cy1);
      clx0 = Math.max(0, clx0); cly0 = Math.max(0, cly0); clx1 = Math.min(IMG_W, clx1); cly1 = Math.min(IMG_H, cly1);
      const bx0 = fullRedraw ? 0 : Math.min(prevDirtyRect[0], cx0);
      const by0 = fullRedraw ? 0 : Math.min(prevDirtyRect[1], cy0);
      const bx1 = fullRedraw ? IMG_W : Math.max(prevDirtyRect[2], cx1);
      const by1 = fullRedraw ? IMG_H : Math.max(prevDirtyRect[3], cy1);
      dirtyCanvasKey = useDirtyRect ? camLayerKey : null;
      prevDirtyRect = [cx0, cy0, cx1, cy1];
      prevLinRect = [clx0, cly0, clx1, cly1];
      prevDirtyRects = curDirtyRects;

      const tPut0 = performance.now();
      if (bx1 > bx0 && by1 > by0) {
        ctx2d.putImageData(scratchImgData, 0, 0, bx0, by0, bx1 - bx0, by1 - by0);
      }
      return performance.now() - tPut0;
    }

    // =========================================================================
    // M7 G1 DEEP-SEA OCEAN HARBOR CANVAS2D COMPOSITOR (0 LSB vs G1 runtime ref!)
    // =========================================================================
    function compositeOceanCanvas2D(stOc, fObj, L, camLayerKey, useDirtyRect) {
      const outU8 = scratchImgData.data;
      const linBuf = scratchLinBuf;
      const fullRedraw = !useDirtyRect || (dirtyCanvasKey !== camLayerKey) || !L.bg;

      if (fullRedraw) {
        if (L.bg) { linBuf.set(stOc.plateLin); outU8.set(stOc.plateU8); }
        else { linBuf.fill(0); outU8.fill(0); }
      } else {
        const lx0 = prevLinRect[0], ly0 = prevLinRect[1], lx1 = prevLinRect[2], ly1 = prevLinRect[3];
        if (lx1 > lx0 && ly1 > ly0) {
          const cnt3 = (lx1 - lx0) * 3;
          for (let y = ly0; y < ly1; y++) {
            const o3 = (y * IMG_W + lx0) * 3;
            linBuf.set(stOc.plateLin.subarray(o3, o3 + cnt3), o3);
          }
        }
        for (let ri = 0; ri < prevDirtyRects.length; ri++) {
          const pr = prevDirtyRects[ri];
          const px0 = pr[0], py0 = pr[1], px1 = pr[2], py1 = pr[3];
          if (px1 <= px0 || py1 <= py0) continue;
          const cnt4 = (px1 - px0) * 4;
          for (let y = py0; y < py1; y++) {
            const o4 = (y * IMG_W + px0) * 4;
            outU8.set(stOc.plateU8.subarray(o4, o4 + cnt4), o4);
          }
        }
      }

      let cx0 = IMG_W, cy0 = IMG_H, cx1 = 0, cy1 = 0;
      let clx0 = IMG_W, cly0 = IMG_H, clx1 = 0, cly1 = 0;
      const curDirtyRects = [];
      const addRect = (x0, y0, x1, y1, isLin) => {
        const rx0 = Math.max(0, x0), ry0 = Math.max(0, y0);
        const rx1 = Math.min(IMG_W, x1), ry1 = Math.min(IMG_H, y1);
        if (rx1 <= rx0 || ry1 <= ry0) return;
        curDirtyRects.push([rx0, ry0, rx1, ry1]);
        if (rx0 < cx0) cx0 = rx0;
        if (ry0 < cy0) cy0 = ry0;
        if (rx1 > cx1) cx1 = rx1;
        if (ry1 > cy1) cy1 = ry1;
        if (isLin) {
          if (rx0 < clx0) clx0 = rx0;
          if (ry0 < cly0) cly0 = ry0;
          if (rx1 > clx1) clx1 = rx1;
          if (ry1 > cly1) cly1 = ry1;
        }
      };

      const actorOn = L.oceanActor !== false && (L.worker || L.crate);
      const tR = G1_SHADOW_TINT[0] * 0.30, tG = G1_SHADOW_TINT[1] * 0.30, tB = G1_SHADOW_TINT[2] * 0.30;

      // Layer 1: Height-attenuated pelagic seabed shadow (exact G1 Rec.709 linear tint)
      if (L.shadow && fObj && fObj.shadow) {
        const sh = fObj.shadow;
        const [sx0, sy0, sw, shH] = sh.roi;
        addRect(sx0, sy0, sx0 + sw, sy0 + shH, true);
        const sData = sh.data;
        for (let y = 0; y < shH; y++) {
          const gyRow = (sy0 + y) * IMG_W + sx0, sRow = y * sw;
          for (let x = 0; x < sw; x++) {
            const rawA = sData[sRow + x];
            if (rawA === 0) continue;
            const a = rawA / 255, omA = 1 - a;
            const gi = gyRow + x, p3 = gi * 3, o4 = gi << 2;
            const pr = linBuf[p3], pg = linBuf[p3 + 1], pb = linBuf[p3 + 2];
            const nr = pr * omA + (pr * 0.35 + tR) * a;
            const ng = pg * omA + (pg * 0.35 + tG) * a;
            const nb = pb * omA + (pb * 0.35 + tB) * a;
            linBuf[p3] = nr; linBuf[p3 + 1] = ng; linBuf[p3 + 2] = nb;
            outU8[o4] = linToU8Exact(nr); outU8[o4 + 1] = linToU8Exact(ng); outU8[o4 + 2] = linToU8Exact(nb); outU8[o4 + 3] = 255;
          }
        }
      }

      // Layer 2: Non-humanoid deep-sea carrier with exact 0-AA RG16+ID occlusion (ID=52 coral arch = 2,157 px on f008!)
      let occ52 = 0;
      if (actorOn && fObj && fObj.actor) {
        const act = fObj.actor;
        const [ax0, ay0, aw, ah] = act.roi;
        addRect(ax0, ay0, ax0 + aw, ay0 + ah, false);
        const aRgba = act.rgba, aZEff = act.zEff;
        const statZ = stOc.statZ, statId = stOc.statId;
        for (let y = 0; y < ah; y++) {
          const gyRow = (ay0 + y) * IMG_W + ax0, aRow = y * aw;
          for (let x = 0; x < aw; x++) {
            const li = aRow + x;
            const s4 = li << 2;
            const rawA = aRgba[s4 + 3];
            if (rawA === 0) continue;
            const gi = gyRow + x;
            const a = rawA / 255;
            const inFront = aZEff[li] <= (statZ[gi] + G1_DEPTH_EPS);
            if (!inFront) {
              if (a > 0.02 && statId[gi] === 52) occ52 += 1;
              continue;
            }
            const omA = 1 - a;
            const p3 = gi * 3, o4 = gi << 2;
            const nr = SRGB_TO_LIN[aRgba[s4]] * a + linBuf[p3] * omA;
            const ng = SRGB_TO_LIN[aRgba[s4 + 1]] * a + linBuf[p3 + 1] * omA;
            const nb = SRGB_TO_LIN[aRgba[s4 + 2]] * a + linBuf[p3 + 2] * omA;
            outU8[o4] = linToU8Exact(nr); outU8[o4 + 1] = linToU8Exact(ng); outU8[o4 + 2] = linToU8Exact(nb); outU8[o4 + 3] = 255;
          }
        }
      }
      state.lastG1CoralArch52OccludedPx = occ52;

      cx0 = Math.max(0, cx0); cy0 = Math.max(0, cy0); cx1 = Math.min(IMG_W, cx1); cy1 = Math.min(IMG_H, cy1);
      clx0 = Math.max(0, clx0); cly0 = Math.max(0, cly0); clx1 = Math.min(IMG_W, clx1); cly1 = Math.min(IMG_H, cly1);
      const bx0 = fullRedraw ? 0 : Math.min(prevDirtyRect[0], cx0);
      const by0 = fullRedraw ? 0 : Math.min(prevDirtyRect[1], cy0);
      const bx1 = fullRedraw ? IMG_W : Math.max(prevDirtyRect[2], cx1);
      const by1 = fullRedraw ? IMG_H : Math.max(prevDirtyRect[3], cy1);
      dirtyCanvasKey = useDirtyRect ? camLayerKey : null;
      prevDirtyRect = [cx0, cy0, cx1, cy1];
      prevLinRect = [clx0, cly0, clx1, cly1];
      prevDirtyRects = curDirtyRects;

      const tPut0 = performance.now();
      if (bx1 > bx0 && by1 > by0) {
        ctx2d.putImageData(scratchImgData, 0, 0, bx0, by0, bx1 - bx0, by1 - by0);
      }
      return performance.now() - tPut0;
    }

    // =========================================================================
    // WEBGL2 PASS 2 (14), PASS 3 L4+E8 (7), & PASS 4 G1 OCEAN (5) — ALL <= 16!
    // =========================================================================
    function drawWebGL2Frame(cam, stG, basePlateTex, pass1Ms, rois, L, dynTexs) {
      const tDraw0 = performance.now();
      gl.bindFramebuffer(gl.FRAMEBUFFER, null);
      gl.viewport(0, 0, IMG_W, IMG_H);
      gl.useProgram(dynProg);
      gl.bindVertexArray(glVao);

      const bindU = (unit, loc, tex) => {
        gl.activeTexture(gl.TEXTURE0 + unit);
        gl.bindTexture(gl.TEXTURE_2D, tex || dummyTex);
        gl.uniform1i(loc, unit);
      };
      const isSh = cam === "Cam_M4_Shelter";
      const isLb = cam === "Cam_M1_Lookback";
      bindU(0, dynLocs.uBasePlate, basePlateTex);
      bindU(1, dynLocs.uStaticRg16, stG.statRg16.tex);
      bindU(2, dynLocs.uStaticMasks, isSh ? dummyTex : stG.staticMasks.tex);
      bindU(3, dynLocs.uDeckAlpha, dynTexs.deck ? dynTexs.deck.tex : dummyTex);
      bindU(4, dynLocs.uRole2Shadow, dynTexs.r2Shadow ? dynTexs.r2Shadow.tex : dummyTex);
      bindU(5, dynLocs.uWaterRgba, dynTexs.water ? dynTexs.water.tex : dummyTex);
      bindU(6, dynLocs.uShipRgba, dynTexs.shipRgba ? dynTexs.shipRgba.tex : dummyTex);
      bindU(7, dynLocs.uShipRg16, dynTexs.shipRg16 ? dynTexs.shipRg16.tex : dummyTex);
      bindU(8, dynLocs.uWorkerRgba, dynTexs.workerRgba ? dynTexs.workerRgba.tex : dummyTex);
      bindU(9, dynLocs.uWorkerRg16, dynTexs.workerRg16 ? dynTexs.workerRg16.tex : dummyTex);
      bindU(10, dynLocs.uCrateRgba, dynTexs.crateRgba ? dynTexs.crateRgba.tex : dummyTex);
      bindU(11, dynLocs.uCrateRg16, dynTexs.crateRg16 ? dynTexs.crateRg16.tex : dummyTex);
      bindU(12, dynLocs.uRole2Rgba, dynTexs.role2Rgba ? dynTexs.role2Rgba.tex : dummyTex);
      bindU(13, dynLocs.uRole2Rg16, dynTexs.role2Rg16 ? dynTexs.role2Rg16.tex : dummyTex);

      gl.uniform2i(dynLocs.uRes, IMG_W, IMG_H);
      gl.uniform4iv(dynLocs.uDeckRoi, rois.deck);
      gl.uniform4iv(dynLocs.uWaterRoi, rois.water);
      gl.uniform4iv(dynLocs.uShipRoi, rois.ship);
      gl.uniform4iv(dynLocs.uWorkerRoi, rois.worker);
      gl.uniform4iv(dynLocs.uCrateRoi, rois.crate);
      gl.uniform4iv(dynLocs.uRole2Roi, rois.role2 || [0, 0, 0, 0]);

      const enDeck = !!(L.shadow && dynTexs.deck);
      const enR2Sh = !!(!isSh && L.shadow && dynTexs.r2Shadow);
      const enWater = !!(L.water && L.ship && dynTexs.water);
      const enShip = !!(L.ship && dynTexs.shipRgba && dynTexs.shipRg16);
      const enWorker = !!(L.worker && dynTexs.workerRgba && dynTexs.workerRg16);
      const enCrate = !!(L.crate && dynTexs.crateRgba && dynTexs.crateRg16);
      const enRole2 = !!(!isSh && dynTexs.role2Rgba && dynTexs.role2Rg16);

      gl.uniform1i(dynLocs.uCamKind, isSh ? 2 : (isLb ? 1 : 0));
      gl.uniform1i(dynLocs.uEnableBg, L.bg ? 1 : 0);
      gl.uniform1i(dynLocs.uEnableDeck, enDeck ? 1 : 0);
      gl.uniform1i(dynLocs.uEnableRole2Shadow, enR2Sh ? 1 : 0);
      gl.uniform1i(dynLocs.uEnableWater, enWater ? 1 : 0);
      gl.uniform1i(dynLocs.uEnableShip, enShip ? 1 : 0);
      gl.uniform1i(dynLocs.uEnableWorker, enWorker ? 1 : 0);
      gl.uniform1i(dynLocs.uEnableCrate, enCrate ? 1 : 0);
      gl.uniform1i(dynLocs.uEnableRole2, enRole2 ? 1 : 0);

      gl.uniform1i(dynLocs.uDeckMode, (!isSh && stG.cfg.deckMode === "m1_tint") ? 1 : 0);
      gl.uniform1i(dynLocs.uNeighbor8, (isSh || stG.cfg.neighbor8) ? 1 : 0);
      gl.uniform1f(dynLocs.uAaAlphaMin, isSh ? (2.5 / 255.0) : 0.0);
      const tint = (!isSh && stG.cfg.deckTintLin) ? stG.cfg.deckTintLin : [0.30, 0.36, 0.42];
      const flr = (!isSh && stG.cfg.shadowFloorLin) ? stG.cfg.shadowFloorLin : [0.022, 0.017, 0.012];
      gl.uniform3f(dynLocs.uDeckTint, tint[0], tint[1], tint[2]);
      gl.uniform3f(dynLocs.uShadowFloor, flr[0], flr[1], flr[2]);

      const glCamLayerKey = `land|${cam}|${staticCompositeKey(cam)}|${L.bg?1:0}${L.wetness?1:0}${L.w4?1:0}${L.shadow?1:0}${L.water?1:0}${L.ship?1:0}${L.worker?1:0}${L.crate?1:0}${state.role2Enabled&&L.role2?1:0}`;

      let cx0 = IMG_W, cy0 = IMG_H, cx1 = 0, cy1 = 0;
      const expandRect = (r) => {
        if (r && r[2] > 0 && r[3] > 0) {
          if (r[0] < cx0) cx0 = r[0];
          if (r[1] < cy0) cy0 = r[1];
          if (r[0] + r[2] > cx1) cx1 = r[0] + r[2];
          if (r[1] + r[3] > cy1) cy1 = r[1] + r[3];
        }
      };
      if (enDeck || enR2Sh) expandRect(rois.deck);
      if (enWater) expandRect(rois.water);
      if (enShip) expandRect(rois.ship);
      if (enWorker) expandRect(rois.worker);
      if (enCrate) expandRect(rois.crate);
      if (enRole2) expandRect(rois.role2);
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

      // Explicit completion fence inside drawn region (forces full rasterizer completion!)
      gl.readPixels(fenceX, fenceY, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, fencePx);
      const tFenceEnd = performance.now();
      return {
        pass1Ms,
        drawSubmitMs: tDrawEnd - tDraw0,
        fenceMs: tFenceEnd - tDrawEnd,
      };
    }

    function drawWebGL2L4Frame(stL4G, fObjG, lodTier, L) {
      const tDraw0 = performance.now();
      gl.bindFramebuffer(gl.FRAMEBUFFER, null);
      gl.viewport(0, 0, IMG_W, IMG_H);
      gl.useProgram(l4Prog);
      gl.bindVertexArray(glVao);

      const bindU = (unit, loc, tex) => {
        gl.activeTexture(gl.TEXTURE0 + unit);
        gl.bindTexture(gl.TEXTURE_2D, tex || dummyTex);
        gl.uniform1i(loc, unit);
      };
      const actorOn = L.l4Actor !== false && (L.worker || L.crate);
      const enSh = !!(L.shadow && fObjG && fObjG.shadow);
      const aRgbaTex = fObjG ? (lodTier === "B" ? fObjG.actorBRgba : fObjG.actorARgba) : null;
      const aRg16Tex = fObjG ? (lodTier === "B" ? fObjG.actorBRg16 : fObjG.actorARg16) : null;
      const enAct = !!(actorOn && aRgbaTex && aRg16Tex);
      const plateTex = (state.l4BronzeEnabled && stL4G.bronzePlate) ? stL4G.bronzePlate.tex : stL4G.plate.tex;
      const enW5 = !!(isL4W5Active() && stL4G.w5Mask);

      bindU(0, l4Locs.uPlate, plateTex);
      bindU(1, l4Locs.uStatRg16, stL4G.statRg16.tex);
      bindU(2, l4Locs.uFloorRecv, stL4G.floorRecv.tex);
      bindU(3, l4Locs.uFloorShadow, enSh ? fObjG.shadow.tex : dummyTex);
      bindU(4, l4Locs.uActorRgba, enAct ? aRgbaTex.tex : dummyTex);
      bindU(5, l4Locs.uActorRg16, enAct ? aRg16Tex.tex : dummyTex);
      bindU(6, l4Locs.uW5Mask, enW5 ? stL4G.w5Mask.tex : dummyTex);

      gl.uniform2i(l4Locs.uRes, IMG_W, IMG_H);
      gl.uniform4iv(l4Locs.uShadowRoi, L4_CFG.shadowRoi);
      gl.uniform4iv(l4Locs.uActorRoi, L4_CFG.actorRoi);
      gl.uniform1i(l4Locs.uEnableBg, L.bg ? 1 : 0);
      gl.uniform1i(l4Locs.uEnableShadow, enSh ? 1 : 0);
      gl.uniform1i(l4Locs.uEnableActor, enAct ? 1 : 0);
      gl.uniform1i(l4Locs.uEnableW5, enW5 ? 1 : 0);
      gl.uniform1i(l4Locs.uW5EnableB, state.l4W5EnableB ? 1 : 0);
      gl.uniform4f(l4Locs.uW5Loads, state.l4W5Dust, state.l4W5Damp, state.l4W5Age, state.l4W5Maint);
      gl.uniform1f(l4Locs.uDepthStep, DEPTH_STEP_M);
      gl.uniform1f(l4Locs.uDepthEps, L4_DEPTH_EPS);

      const glCamLayerKey = `land|Cam_L4_Warehouse|${lodTier}|${l4W5StateKey()}|${L.bg?1:0}${enSh?1:0}${enAct?1:0}`;
      let cx0 = IMG_W, cy0 = IMG_H, cx1 = 0, cy1 = 0;
      const expandRect = (r) => {
        if (r && r[2] > 0 && r[3] > 0) {
          if (r[0] < cx0) cx0 = r[0];
          if (r[1] < cy0) cy0 = r[1];
          if (r[0] + r[2] > cx1) cx1 = r[0] + r[2];
          if (r[1] + r[3] > cy1) cy1 = r[1] + r[3];
        }
      };
      if (enSh) expandRect(L4_CFG.shadowRoi);
      if (enAct) expandRect(L4_CFG.actorRoi);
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

      gl.readPixels(fenceX, fenceY, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, fencePx);
      const tFenceEnd = performance.now();
      return {
        pass1Ms: 0,
        drawSubmitMs: tDrawEnd - tDraw0,
        fenceMs: tFenceEnd - tDrawEnd,
      };
    }

    function drawWebGL2OceanFrame(stOcG, fObjG, g1Frame, L) {
      const tDraw0 = performance.now();
      gl.bindFramebuffer(gl.FRAMEBUFFER, null);
      gl.viewport(0, 0, IMG_W, IMG_H);
      gl.useProgram(oceanProg);
      gl.bindVertexArray(glVao);

      const bindU = (unit, loc, tex) => {
        gl.activeTexture(gl.TEXTURE0 + unit);
        gl.bindTexture(gl.TEXTURE_2D, tex || dummyTex);
        gl.uniform1i(loc, unit);
      };
      const fm = G1_CFG.frames[g1Frame];
      const actorOn = L.oceanActor !== false && (L.worker || L.crate);
      const enSh = !!(L.shadow && fObjG && fObjG.shadow);
      const enAct = !!(actorOn && fObjG && fObjG.actorRgba && fObjG.actorRg16);

      bindU(0, oceanLocs.uOceanPlate, stOcG.plate.tex);
      bindU(1, oceanLocs.uOceanStatRg16, stOcG.statRg16.tex);
      bindU(2, oceanLocs.uOceanShadow, enSh ? fObjG.shadow.tex : dummyTex);
      bindU(3, oceanLocs.uOceanActorRgba, enAct ? fObjG.actorRgba.tex : dummyTex);
      bindU(4, oceanLocs.uOceanActorRg16, enAct ? fObjG.actorRg16.tex : dummyTex);

      gl.uniform2i(oceanLocs.uRes, IMG_W, IMG_H);
      gl.uniform4iv(oceanLocs.uShadowRoi, fm.shadowRoi);
      gl.uniform4iv(oceanLocs.uActorRoi, fm.actorRoi);
      gl.uniform1i(oceanLocs.uEnableBg, L.bg ? 1 : 0);
      gl.uniform1i(oceanLocs.uEnableShadow, enSh ? 1 : 0);
      gl.uniform1i(oceanLocs.uEnableActor, enAct ? 1 : 0);
      gl.uniform1f(oceanLocs.uDepthStep, DEPTH_STEP_M);
      gl.uniform1f(oceanLocs.uDepthEps, G1_DEPTH_EPS);
      gl.uniform3f(oceanLocs.uShadowTint, G1_SHADOW_TINT[0], G1_SHADOW_TINT[1], G1_SHADOW_TINT[2]);

      const glCamLayerKey = `ocean|Cam_G1_OceanHarbor|${L.bg?1:0}${enSh?1:0}${enAct?1:0}`;
      let cx0 = IMG_W, cy0 = IMG_H, cx1 = 0, cy1 = 0;
      const expandRect = (r) => {
        if (r && r[2] > 0 && r[3] > 0) {
          if (r[0] < cx0) cx0 = r[0];
          if (r[1] < cy0) cy0 = r[1];
          if (r[0] + r[2] > cx1) cx1 = r[0] + r[2];
          if (r[1] + r[3] > cy1) cy1 = r[1] + r[3];
        }
      };
      if (enSh) expandRect(fm.shadowRoi);
      if (enAct) expandRect(fm.actorRoi);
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

      gl.readPixels(fenceX, fenceY, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, fencePx);
      const tFenceEnd = performance.now();
      return {
        pass1Ms: 0,
        drawSubmitMs: tDrawEnd - tDraw0,
        fenceMs: tFenceEnd - tDrawEnd,
      };
    }

    // =========================================================================
    // MAIN UNIFIED RENDER ENTRY (Land 4-Cam + E8-L4 + G1 Deep-Sea Ocean Harbor)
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

    function evaluateWarehouseStoreEvent(l4f, isForwardStep) {
      if (!state.gateAllowed) return;
      if (isForwardStep && l4f >= L4_STORE_F && state.warehouseStoredArmed) {
        state.warehouseStoredCount += 1;
        state.warehouseStoredArmed = false;
      }
    }

    function evaluateOceanDockEvent(g1f, isForwardStep) {
      if (!state.gateAllowed) return;
      if (isForwardStep && g1f >= G1_DOCK_F && state.oceanPodDockedArmed) {
        state.oceanPodDockedCount += 1;
        state.oceanPodDockedArmed = false;
      }
    }

    // Loads all uncached outdoor Canvas2D dynamic layers in parallel and collapses 4-5 straight-alpha
    // readerGl.readPixels() stalls into ONE single batchExtractStraightRgba() call per frame (0 LSB exact!).
    async function loadOutdoorFrameCpuBatched(targetCam, targetFrame, isSh, L, n8, aaMin, r2On, frameStats, myRenderEpoch) {
      let rois, deckSpec = null, deckIsRgba = false, r2ShdSpec = null, waterSpec = null;
      let shipSpecs = null, workerSpecs = null, crateSpecs = null, role2Specs = null;
      if (isSh) {
        const sp = getShelterFrameSpecs(targetFrame);
        rois = { deck: CFG.shelterRois.dyn, water: CFG.shelterRois.water, ship: CFG.shelterRois.ship, worker: CFG.shelterRois.dyn, crate: CFG.shelterRois.dyn, role2: [0, 0, 0, 0] };
        if (L.shadow) { deckSpec = sp.deck; deckIsRgba = true; }
        if (L.water && L.ship) waterSpec = sp.water;
        if (L.worker) workerSpecs = { rgba: sp.workerRgba, rg16: sp.workerRg16, n8: true, aaMin: 2 };
        if (L.crate) crateSpecs = { rgba: sp.crateRgba, rg16: sp.crateRg16, n8: true, aaMin: 2 };
      } else {
        const refs = getM3FrameRefs(targetCam, targetFrame);
        const m3r = getM3Rois(targetCam, targetFrame);
        const r2s = r2On ? getRole2FrameSpecs(targetCam, targetFrame) : null;
        rois = { ...m3r, role2: r2s ? r2s.roi : [0, 0, 0, 0] };
        const mk = (rel) => ({ kind: "m3", key: "m3:" + rel, rel });
        if (L.shadow) { deckSpec = mk(refs.deck_alpha); deckIsRgba = false; }
        if (L.shadow && r2s) r2ShdSpec = r2s.shadow;
        if (L.water && L.ship) waterSpec = mk(refs.water_rgba);
        if (L.ship) shipSpecs = { rgba: mk(refs.ship_rgba), rg16: mk(refs.ship_rg16), n8, aaMin };
        if (L.worker) workerSpecs = { rgba: mk(refs.worker_rgba), rg16: mk(refs.worker_rg16), n8, aaMin };
        if (L.crate) crateSpecs = { rgba: mk(refs.crate_rgba), rg16: mk(refs.crate_rg16), n8, aaMin };
        if (r2s) role2Specs = { rgba: r2s.rgba, rg16: r2s.rg16, n8, aaMin: 0 };
      }

      const touchHit = (ck) => {
        if (!dynCpuCache.has(ck)) return null;
        const h = dynCpuCache.get(ck);
        h.frames.add(targetFrame);
        h.lastUsedSeq = ++lruSeq;
        return h;
      };

      let deckObj = deckSpec ? touchHit(deckSpec.key) : null;
      let r2ShdObj = r2ShdSpec ? touchHit(r2ShdSpec.key) : null;
      let waterObj = waterSpec ? touchHit(waterSpec.key) : null;
      let shipObj = shipSpecs ? touchHit(shipSpecs.rgba.key + "|" + shipSpecs.rg16.key) : null;
      let workerObj = workerSpecs ? touchHit(workerSpecs.rgba.key + "|" + workerSpecs.rg16.key) : null;
      let crateObj = crateSpecs ? touchHit(crateSpecs.rgba.key + "|" + crateSpecs.rg16.key) : null;
      let role2Obj = role2Specs ? touchHit(role2Specs.rgba.key + "|" + role2Specs.rg16.key) : null;

      const useImgDec = state.imgDecEnabled;
      const jobs = [];
      const addJob = (slot, spec, straight, keepBgr) => {
        jobs.push({
          slot, spec, straight,
          p: useImgDec ? acquirePixels(spec, straight, false, frameStats, !!keepBgr) : acquireBitmap(spec, straight, false, frameStats),
        });
      };
      if (deckSpec && !deckObj) addJob("deck", deckSpec, deckIsRgba, !deckIsRgba);
      if (r2ShdSpec && !r2ShdObj) addJob("r2Shd", r2ShdSpec, false, true);
      if (waterSpec && !waterObj) addJob("water", waterSpec, true, false);
      if (shipSpecs && !shipObj) { addJob("shipR", shipSpecs.rgba, true, false); addJob("shipZ", shipSpecs.rg16, false, true); }
      if (workerSpecs && !workerObj) { addJob("wkR", workerSpecs.rgba, true, false); addJob("wkZ", workerSpecs.rg16, false, true); }
      if (crateSpecs && !crateObj) { addJob("crR", crateSpecs.rgba, true, false); addJob("crZ", crateSpecs.rg16, false, true); }
      if (role2Specs && !role2Obj) { addJob("r2R", role2Specs.rgba, true, false); addJob("r2Z", role2Specs.rg16, false, true); }

      if (jobs.length > 0) {
        const vals = await Promise.all(jobs.map((j) => j.p));
        try {
          if (injectedDelayRule && injectedDelayRule.cam === targetCam && injectedDelayRule.frame === targetFrame && injectedDelayRule.delayMs > 0) {
            await new Promise((r) => setTimeout(r, injectedDelayRule.delayMs));
          }
          if (myRenderEpoch !== navEpoch || state.ecosystem !== "land" || targetCam !== state.camera || targetFrame !== state.worldFrame) {
            return { stale: true };
          }
          const pxBySlot = {};
          if (useImgDec) {
            for (let i = 0; i < jobs.length; i++) pxBySlot[jobs[i].slot] = vals[i];
          } else {
            const straightItems = [];
            for (let i = 0; i < jobs.length; i++) {
              if (jobs[i].straight) straightItems.push({ key: jobs[i].slot, bm: vals[i] });
            }
            const straightMap = batchExtractStraightRgba(straightItems);
            for (let i = 0; i < jobs.length; i++) {
              const s = jobs[i].slot;
              pxBySlot[s] = jobs[i].straight ? straightMap.get(s) : extractPixelsFromBitmap(vals[i], false);
            }
          }

          const make1Ch = (o, kind, ck) => {
            const n = o.w * o.h;
            const a1 = new Uint8Array(n);
            const chOff = o.isBgr ? 2 : 0;
            const src = o.data;
            for (let i = 0; i < n; i++) a1[i] = src[(i << 2) + chOff];
            const ent = { kind, cam: targetCam, frames: new Set([targetFrame]), w: o.w, h: o.h, data: a1, bytes: a1.byteLength, lastUsedSeq: ++lruSeq, pinned: false };
            dynCpuCache.set(ck, ent);
            return ent;
          };
          const makeRgba = (o, kind, ck) => {
            const ent = { kind, cam: targetCam, frames: new Set([targetFrame]), w: o.w, h: o.h, data: o.data, bytes: o.data.byteLength, lastUsedSeq: ++lruSeq, pinned: false };
            dynCpuCache.set(ck, ent);
            return ent;
          };
          const makeActor = (ro, zo, specs) => {
            const zFill = decodeAndFillActorDepth(zo.data, !!zo.isBgr, ro.data, ro.w, ro.h, specs.n8, specs.aaMin);
            const ck = specs.rgba.key + "|" + specs.rg16.key;
            const ent = { kind: "actor", cam: targetCam, frames: new Set([targetFrame]), w: ro.w, h: ro.h, rgba: ro.data, zFill, bytes: ro.data.byteLength + zFill.byteLength, lastUsedSeq: ++lruSeq, pinned: false };
            dynCpuCache.set(ck, ent);
            return ent;
          };

          if (pxBySlot.deck) {
            deckObj = deckIsRgba ? makeRgba(pxBySlot.deck, "deck", deckSpec.key) : make1Ch(pxBySlot.deck, "deck", deckSpec.key);
          }
          if (pxBySlot.r2Shd) r2ShdObj = make1Ch(pxBySlot.r2Shd, "deck_r2", r2ShdSpec.key);
          if (pxBySlot.water) waterObj = makeRgba(pxBySlot.water, "water", waterSpec.key);
          if (pxBySlot.shipR && pxBySlot.shipZ) shipObj = makeActor(pxBySlot.shipR, pxBySlot.shipZ, shipSpecs);
          if (pxBySlot.wkR && pxBySlot.wkZ) workerObj = makeActor(pxBySlot.wkR, pxBySlot.wkZ, workerSpecs);
          if (pxBySlot.crR && pxBySlot.crZ) crateObj = makeActor(pxBySlot.crR, pxBySlot.crZ, crateSpecs);
          if (pxBySlot.r2R && pxBySlot.r2Z) role2Obj = makeActor(pxBySlot.r2R, pxBySlot.r2Z, role2Specs);
          updateMemoryTelemetry();
        } finally {
          if (!useImgDec) {
            for (let i = 0; i < vals.length; i++) {
              if (vals[i]) { try { vals[i].close(); } catch (_) {} }
            }
          }
        }
      } else {
        if (injectedDelayRule && injectedDelayRule.cam === targetCam && injectedDelayRule.frame === targetFrame && injectedDelayRule.delayMs > 0) {
          await new Promise((r) => setTimeout(r, injectedDelayRule.delayMs));
        }
        if (myRenderEpoch !== navEpoch || state.ecosystem !== "land" || targetCam !== state.camera || targetFrame !== state.worldFrame) {
          return { stale: true };
        }
      }
      return { stale: false, rois, deckObj, r2ShdObj, waterObj, shipObj, workerObj, crateObj, role2Obj };
    }

    async function renderL4Frame(t0, myRenderEpoch, streamContinue, camChanged) {
      const targetL4F = state.l4Frame;
      const lodTier = state.l4LodTier === "B" ? "B" : "A";
      const L = state.layers;
      const actorOn = L.l4Actor !== false && (L.worker || L.crate);
      const useGl = state.renderer === "webgl2" && webgl2Available;
      const frameStats = { packFetchMs: 0, packUnpackMs: 0, glUploadMs: 0, lookaheadHit: false };

      if (state.scheduleMode !== "C") {
        scheduleL4Lookahead(targetL4F, validStreamEpoch);
      }

      if (useGl) {
        const [stL4G, fObjG] = await Promise.all([
          ensureL4StaticGpu(false, frameStats),
          getL4FrameGpu(targetL4F, lodTier, !!L.shadow, actorOn, false, frameStats),
        ]);
        if (injectedDelayRule && injectedDelayRule.cam === "Cam_L4_Warehouse" && injectedDelayRule.frame === targetL4F && injectedDelayRule.delayMs > 0) {
          await new Promise((r) => setTimeout(r, injectedDelayRule.delayMs));
        }
        if (myRenderEpoch !== navEpoch || state.ecosystem !== "land" || state.camera !== "Cam_L4_Warehouse" || targetL4F !== state.l4Frame) {
          telemetry.staleDiscardedCount += 1;
          return false;
        }
        const tAfterDec = performance.now();
        const glTim = drawWebGL2L4Frame(stL4G, fObjG, lodTier, L);
        const tEnd = performance.now();

        if (frameStats.lookaheadHit) telemetry.lookaheadHits += 1; else telemetry.foregroundMisses += 1;
        state.lastCommittedCamera = "Cam_L4_Warehouse";
        state.lastCommittedFrame = targetL4F;
        state.lastRenderMs = Number((tEnd - t0).toFixed(2));
        const decodeOnlyMs = Math.max(0, (tAfterDec - t0) - frameStats.glUploadMs);
        telemetry.lastPhaseMs = {
          packFetchMs: 0, packUnpackMs: 0,
          decodeReadyMs: Number(decodeOnlyMs.toFixed(2)),
          compositeMs: Number((glTim.drawSubmitMs + glTim.fenceMs).toFixed(2)),
          putImageMs: 0,
          glUploadMs: Number(frameStats.glUploadMs.toFixed(2)),
          glPass1Ms: 0,
          glDrawSubmitMs: Number(glTim.drawSubmitMs.toFixed(2)),
          glFenceMs: Number(glTim.fenceMs.toFixed(2)),
          totalCommitMs: Number((tEnd - t0).toFixed(2)),
          fromLookaheadHit: frameStats.lookaheadHit,
        };
        evictCaches();
        if (onHudUpdate) onHudUpdate();
        return true;
      }

      const [stL4, fObj] = await Promise.all([
        ensureL4StaticCpu(false, frameStats),
        getL4FrameCpu(targetL4F, lodTier, !!L.shadow, actorOn, false, frameStats),
      ]);
      if (injectedDelayRule && injectedDelayRule.cam === "Cam_L4_Warehouse" && injectedDelayRule.frame === targetL4F && injectedDelayRule.delayMs > 0) {
        await new Promise((r) => setTimeout(r, injectedDelayRule.delayMs));
      }
      if (myRenderEpoch !== navEpoch || state.ecosystem !== "land" || state.camera !== "Cam_L4_Warehouse" || targetL4F !== state.l4Frame) {
        telemetry.staleDiscardedCount += 1;
        return false;
      }
      const { plateU8, plateLin, w5Key } = resolveL4ActivePlateCpu(stL4);
      const tDecEnd = performance.now();
      const camLayerKey = `land|Cam_L4_Warehouse|${lodTier}|${w5Key}|${L.bg?1:0}${L.shadow?1:0}${actorOn?1:0}`;
      const putMs = compositeL4Canvas2D(stL4, plateU8, plateLin, fObj, lodTier, L, camLayerKey, state.scheduleMode !== "C");
      const tEnd = performance.now();

      if (frameStats.lookaheadHit) telemetry.lookaheadHits += 1; else telemetry.foregroundMisses += 1;
      state.lastCommittedCamera = "Cam_L4_Warehouse";
      state.lastCommittedFrame = targetL4F;
      state.lastRenderMs = Number((tEnd - t0).toFixed(2));
      telemetry.lastPhaseMs = {
        packFetchMs: 0, packUnpackMs: 0,
        decodeReadyMs: Number((tDecEnd - t0).toFixed(2)),
        compositeMs: Number(((tEnd - tDecEnd) - putMs).toFixed(2)),
        putImageMs: Number(putMs.toFixed(2)),
        glUploadMs: 0, glPass1Ms: 0, glDrawSubmitMs: 0, glFenceMs: 0,
        totalCommitMs: Number((tEnd - t0).toFixed(2)),
        fromLookaheadHit: frameStats.lookaheadHit,
      };
      evictCaches();
      if (onHudUpdate) onHudUpdate();
      return true;
    }

    async function renderOceanFrame(t0, myRenderEpoch, streamContinue, camChanged) {
      const targetG1F = state.oceanFrame;
      const L = state.layers;
      const actorOn = L.oceanActor !== false && (L.worker || L.crate);
      const useGl = state.renderer === "webgl2" && webgl2Available;
      const frameStats = { packFetchMs: 0, packUnpackMs: 0, glUploadMs: 0, lookaheadHit: false };

      if (state.scheduleMode !== "C") {
        scheduleOceanLookahead(targetG1F, validStreamEpoch);
      }

      if (useGl) {
        const [stOcG, fObjG] = await Promise.all([
          ensureOceanStaticGpu(false, frameStats),
          getOceanFrameGpu(targetG1F, !!L.shadow, actorOn, false, frameStats),
        ]);
        if (injectedDelayRule && injectedDelayRule.cam === "Cam_G1_OceanHarbor" && injectedDelayRule.frame === targetG1F && injectedDelayRule.delayMs > 0) {
          await new Promise((r) => setTimeout(r, injectedDelayRule.delayMs));
        }
        if (myRenderEpoch !== navEpoch || state.ecosystem !== "ocean" || targetG1F !== state.oceanFrame) {
          telemetry.staleDiscardedCount += 1;
          return false;
        }
        const tAfterDec = performance.now();
        const glTim = drawWebGL2OceanFrame(stOcG, fObjG, targetG1F, L);
        const tEnd = performance.now();

        if (frameStats.lookaheadHit) telemetry.lookaheadHits += 1; else telemetry.foregroundMisses += 1;
        state.lastCommittedCamera = "Cam_G1_OceanHarbor";
        state.lastCommittedFrame = targetG1F;
        state.lastRenderMs = Number((tEnd - t0).toFixed(2));
        const decodeOnlyMs = Math.max(0, (tAfterDec - t0) - frameStats.glUploadMs);
        telemetry.lastPhaseMs = {
          packFetchMs: 0, packUnpackMs: 0,
          decodeReadyMs: Number(decodeOnlyMs.toFixed(2)),
          compositeMs: Number((glTim.drawSubmitMs + glTim.fenceMs).toFixed(2)),
          putImageMs: 0,
          glUploadMs: Number(frameStats.glUploadMs.toFixed(2)),
          glPass1Ms: 0,
          glDrawSubmitMs: Number(glTim.drawSubmitMs.toFixed(2)),
          glFenceMs: Number(glTim.fenceMs.toFixed(2)),
          totalCommitMs: Number((tEnd - t0).toFixed(2)),
          fromLookaheadHit: frameStats.lookaheadHit,
        };
        evictCaches();
        if (onHudUpdate) onHudUpdate();
        return true;
      }

      const [stOc, fObj] = await Promise.all([
        ensureOceanStaticCpu(false, frameStats),
        getOceanFrameCpu(targetG1F, !!L.shadow, actorOn, false, frameStats),
      ]);
      if (injectedDelayRule && injectedDelayRule.cam === "Cam_G1_OceanHarbor" && injectedDelayRule.frame === targetG1F && injectedDelayRule.delayMs > 0) {
        await new Promise((r) => setTimeout(r, injectedDelayRule.delayMs));
      }
      if (myRenderEpoch !== navEpoch || state.ecosystem !== "ocean" || targetG1F !== state.oceanFrame) {
        telemetry.staleDiscardedCount += 1;
        return false;
      }
      const tDecEnd = performance.now();
      const camLayerKey = `ocean|Cam_G1_OceanHarbor|${L.bg?1:0}${L.shadow?1:0}${actorOn?1:0}`;
      const putMs = compositeOceanCanvas2D(stOc, fObj, L, camLayerKey, state.scheduleMode !== "C");
      const tEnd = performance.now();

      if (frameStats.lookaheadHit) telemetry.lookaheadHits += 1; else telemetry.foregroundMisses += 1;
      state.lastCommittedCamera = "Cam_G1_OceanHarbor";
      state.lastCommittedFrame = targetG1F;
      state.lastRenderMs = Number((tEnd - t0).toFixed(2));
      telemetry.lastPhaseMs = {
        packFetchMs: 0, packUnpackMs: 0,
        decodeReadyMs: Number((tDecEnd - t0).toFixed(2)),
        compositeMs: Number(((tEnd - tDecEnd) - putMs).toFixed(2)),
        putImageMs: Number(putMs.toFixed(2)),
        glUploadMs: 0, glPass1Ms: 0, glDrawSubmitMs: 0, glFenceMs: 0,
        totalCommitMs: Number((tEnd - t0).toFixed(2)),
        fromLookaheadHit: frameStats.lookaheadHit,
      };
      evictCaches();
      if (onHudUpdate) onHudUpdate();
      return true;
    }

    async function renderFrame(streamContinue) {
      const t0 = performance.now();
      syncVisibleCanvas();

      const activeTargetCam = state.ecosystem === "ocean" ? "Cam_G1_OceanHarbor" : state.camera;
      const myRenderEpoch = ++navEpoch;
      const camChanged = state.lastCommittedCamera !== null && activeTargetCam !== state.lastCommittedCamera;
      if (!streamContinue || camChanged) {
        validStreamEpoch = myRenderEpoch;
        closeAndCancelAsyncBitmaps(myRenderEpoch, null, 0, 0, activeTargetCam);
      }

      // E2 State Gate enforced FIRST across BOTH Land & Ocean ecosystems -> 0 px, 0 req, 0 B, simDispatch=0!
      if (!state.gateAllowed) {
        validStreamEpoch = myRenderEpoch + 1;
        closeAndCancelAsyncBitmaps(myRenderEpoch + 1, null, 0, 0, null);
        dirtyCanvasKey = null;
        clearBothCanvases();
        blockedBanner.style.display = "flex";
        blockedMeta.textContent = `sample=${state.buildState} | eco=${state.ecosystem} | verdict=${state.gateVerdict} | simDispatch=0 | prefetch=0`;
        state.lastRenderMs = Number((performance.now() - t0).toFixed(2));
        if (onHudUpdate) onHudUpdate();
        return false;
      }
      blockedBanner.style.display = "none";

      // M7 Goal 3: Ocean ecosystem strictly isolated -> ZERO Land requests!
      if (state.ecosystem === "ocean") {
        return await renderOceanFrame(t0, myRenderEpoch, streamContinue, camChanged);
      }

      if (state.camera === "Cam_M4_Shelter" && !isShelterAllowedAt(state.worldFrame)) {
        telemetry.shelterBlockedOutOfRangeCount += 1;
        state.camera = getCutCamera(state.cutId === "L3_to_L4" ? "B_tail_work" : state.cutId, state.worldFrame);
        if (state.camera === "Cam_M4_Shelter") state.camera = "Cam_E0_Work";
        state.manualCamera = false;
        dirtyCanvasKey = null;
        clearBothCanvases();
        releaseShelterCache();
      }

      const targetCam = state.camera;
      const targetFrame = state.worldFrame;

      if (targetCam === "Cam_L4_Warehouse") {
        return await renderL4Frame(t0, myRenderEpoch, streamContinue, camChanged);
      }

      const L = state.layers;
      const isSh = targetCam === "Cam_M4_Shelter";
      const r2On = isRole2ActiveForCam(targetCam);
      const useGl = state.renderer === "webgl2" && webgl2Available;
      const frameStats = { packFetchMs: 0, packUnpackMs: 0, glUploadMs: 0, lookaheadHit: false };

      if (state.scheduleMode !== "C") {
        scheduleShallowLookahead(targetCam, targetFrame, validStreamEpoch, streamContinue && !camChanged);
      }

      if (useGl) {
        // WEBGL2 MULTI-PASS PATH (Pass 0: 3 samplers, Pass 1: 6 samplers, Pass 2: 14 samplers <= 16!)
        const pSt = ensureStaticGpu(targetCam, false, frameStats);
        const pWet = isWetActive() ? ensureWetnessMasksGpu(targetCam, false, frameStats) : Promise.resolve(null);
        const pW4 = isW4ActiveForCam(targetCam) ? ensureW4MasksGpu(targetCam, false, frameStats) : Promise.resolve(null);
        let pDeck = Promise.resolve(null), pR2Shd = Promise.resolve(null), pWater = Promise.resolve(null);
        let pShipR = Promise.resolve(null), pShipZ = Promise.resolve(null);
        let pWkR = Promise.resolve(null), pWkZ = Promise.resolve(null);
        let pCrR = Promise.resolve(null), pCrZ = Promise.resolve(null);
        let pR2R = Promise.resolve(null), pR2Z = Promise.resolve(null);
        let rois;

        if (isSh) {
          const sp = getShelterFrameSpecs(targetFrame);
          rois = { deck: CFG.shelterRois.dyn, water: CFG.shelterRois.water, ship: CFG.shelterRois.ship, worker: CFG.shelterRois.dyn, crate: CFG.shelterRois.dyn, role2: [0, 0, 0, 0] };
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
          const m3r = getM3Rois(targetCam, targetFrame);
          const r2s = r2On ? getRole2FrameSpecs(targetCam, targetFrame) : null;
          rois = { ...m3r, role2: r2s ? r2s.roi : [0, 0, 0, 0] };
          const mk = (rel) => ({ kind: "m3", key: "m3:" + rel, rel });
          if (L.shadow) pDeck = getDynGpuTex(mk(refs.deck_alpha), "deck", targetCam, targetFrame, false, false, frameStats);
          if (L.shadow && r2s) pR2Shd = getDynGpuTex(r2s.shadow, "deck_r2", targetCam, targetFrame, false, false, frameStats);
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
          if (r2s) {
            pR2R = getDynGpuTex(r2s.rgba, "actor_r2", targetCam, targetFrame, true, false, frameStats);
            pR2Z = getDynGpuTex(r2s.rg16, "actor_r2", targetCam, targetFrame, false, false, frameStats);
          }
        }

        const [stG, wetG, w4G, dT, r2ShT, wT, shRT, shZT, wkRT, wkZT, crRT, crZT, r2RT, r2ZT] = await Promise.all([
          pSt, pWet, pW4, pDeck, pR2Shd, pWater, pShipR, pShipZ, pWkR, pWkZ, pCrR, pCrZ, pR2R, pR2Z,
        ]);
        if (injectedDelayRule && injectedDelayRule.cam === targetCam && injectedDelayRule.frame === targetFrame && injectedDelayRule.delayMs > 0) {
          await new Promise((r) => setTimeout(r, injectedDelayRule.delayMs));
        }
        if (myRenderEpoch !== navEpoch || targetCam !== state.camera || targetFrame !== state.worldFrame) {
          telemetry.staleDiscardedCount += 1;
          return false;
        }
        const tAfterDec = performance.now();
        // Pass 1: rebuild static weathered FBO only if W3b/W4 state changed
        const p1 = runPass1StaticWeather(stG, targetCam, wetG, w4G);
        const dynTexs = {
          deck: dT, r2Shadow: r2ShT, water: wT,
          shipRgba: isSh ? stG.shipRgba : shRT,
          shipRg16: isSh ? stG.shipRg16 : shZT,
          workerRgba: wkRT, workerRg16: wkZT,
          crateRgba: crRT, crateRg16: crZT,
          role2Rgba: r2RT, role2Rg16: r2ZT,
        };
        // Pass 2: dynamic composite (14 samplers <= 16) + completion fence
        const glTim = drawWebGL2Frame(targetCam, stG, p1.tex, p1.ms, rois, L, dynTexs);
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
          compositeMs: Number((glTim.pass1Ms + glTim.drawSubmitMs + glTim.fenceMs).toFixed(2)),
          putImageMs: 0,
          glUploadMs: Number(frameStats.glUploadMs.toFixed(2)),
          glPass1Ms: Number(glTim.pass1Ms.toFixed(2)),
          glDrawSubmitMs: Number(glTim.drawSubmitMs.toFixed(2)),
          glFenceMs: Number(glTim.fenceMs.toFixed(2)),
          totalCommitMs: Number((tEnd - t0).toFixed(2)),
          fromLookaheadHit: frameStats.lookaheadHit,
        };
        evictCaches();
        if (onHudUpdate) onHudUpdate();
        return true;
      }

      // CANVAS2D PATH (Mode D+ Dirty-Rect or Mode C Full-Frame)
      const st = await ensureStaticCpu(targetCam, false, frameStats);
      const { plateU8, plateLin, compKey } = await ensureStaticWeatheredPlateCpu(st, targetCam, frameStats);
      const n8 = !!st.cfg.neighbor8;
      const aaMin = isSh ? 2 : 0;

      let rois, deckObj, r2ShdObj, waterObj, shipObj, workerObj, crateObj, role2Obj;
      if (state.imgDecEnabled || (state.batchReadEnabled && readerGl)) {
        const res = await loadOutdoorFrameCpuBatched(targetCam, targetFrame, isSh, L, n8, aaMin, r2On, frameStats, myRenderEpoch);
        if (res.stale) {
          telemetry.staleDiscardedCount += 1;
          return false;
        }
        ({ rois, deckObj, r2ShdObj, waterObj, shipObj, workerObj, crateObj, role2Obj } = res);
      } else {
        let pDeck = Promise.resolve(null), pR2Shd = Promise.resolve(null), pWater = Promise.resolve(null);
        let pShip = Promise.resolve(null), pWorker = Promise.resolve(null), pCrate = Promise.resolve(null), pRole2 = Promise.resolve(null);
        if (isSh) {
          const sp = getShelterFrameSpecs(targetFrame);
          rois = { deck: CFG.shelterRois.dyn, water: CFG.shelterRois.water, ship: CFG.shelterRois.ship, worker: CFG.shelterRois.dyn, crate: CFG.shelterRois.dyn, role2: [0, 0, 0, 0] };
          if (L.shadow) pDeck = getDynRgbaCpu(sp.deck, "deck", targetCam, targetFrame, false, frameStats);
          if (L.water && L.ship) pWater = getDynRgbaCpu(sp.water, "water", targetCam, targetFrame, false, frameStats);
          if (L.worker) pWorker = getDynActorCpu(sp.workerRgba, sp.workerRg16, targetCam, targetFrame, true, 2, false, frameStats);
          if (L.crate) pCrate = getDynActorCpu(sp.crateRgba, sp.crateRg16, targetCam, targetFrame, true, 2, false, frameStats);
        } else {
          const refs = getM3FrameRefs(targetCam, targetFrame);
          const m3r = getM3Rois(targetCam, targetFrame);
          const r2s = r2On ? getRole2FrameSpecs(targetCam, targetFrame) : null;
          rois = { ...m3r, role2: r2s ? r2s.roi : [0, 0, 0, 0] };
          const mk = (rel) => ({ kind: "m3", key: "m3:" + rel, rel });
          if (L.shadow) pDeck = getDyn1ChCpu(mk(refs.deck_alpha), "deck", targetCam, targetFrame, false, frameStats);
          if (L.shadow && r2s) pR2Shd = getDyn1ChCpu(r2s.shadow, "deck_r2", targetCam, targetFrame, false, frameStats);
          if (L.water && L.ship) pWater = getDynRgbaCpu(mk(refs.water_rgba), "water", targetCam, targetFrame, false, frameStats);
          if (L.ship) pShip = getDynActorCpu(mk(refs.ship_rgba), mk(refs.ship_rg16), targetCam, targetFrame, n8, aaMin, false, frameStats);
          if (L.worker) pWorker = getDynActorCpu(mk(refs.worker_rgba), mk(refs.worker_rg16), targetCam, targetFrame, n8, aaMin, false, frameStats);
          if (L.crate) pCrate = getDynActorCpu(mk(refs.crate_rgba), mk(refs.crate_rg16), targetCam, targetFrame, n8, aaMin, false, frameStats);
          if (r2s) pRole2 = getDynActorCpu(r2s.rgba, r2s.rg16, targetCam, targetFrame, n8, 0, false, frameStats);
        }
        [deckObj, r2ShdObj, waterObj, shipObj, workerObj, crateObj, role2Obj] = await Promise.all([
          pDeck, pR2Shd, pWater, pShip, pWorker, pCrate, pRole2,
        ]);
        if (injectedDelayRule && injectedDelayRule.cam === targetCam && injectedDelayRule.frame === targetFrame && injectedDelayRule.delayMs > 0) {
          await new Promise((r) => setTimeout(r, injectedDelayRule.delayMs));
        }
        if (myRenderEpoch !== navEpoch || targetCam !== state.camera || targetFrame !== state.worldFrame) {
          telemetry.staleDiscardedCount += 1;
          return false;
        }
      }

      const tDecEnd = performance.now();
      const actList = [];
      if (L.crate && crateObj) actList.push({ prio: 0, roi: rois.crate, w: crateObj.w, rgba: crateObj.rgba, z: crateObj.zFill });
      if (L.worker && workerObj) actList.push({ prio: 1, roi: rois.worker, w: workerObj.w, rgba: workerObj.rgba, z: workerObj.zFill });
      if (r2On && role2Obj) actList.push({ prio: 1.5, roi: rois.role2, w: role2Obj.w, rgba: role2Obj.rgba, z: role2Obj.zFill });
      if (L.ship) {
        if (isSh && st.shipObj) actList.push({ prio: 2, roi: st.shipObj.roi, w: st.shipObj.w, rgba: st.shipObj.rgba, z: st.shipObj.zFill });
        else if (shipObj) actList.push({ prio: 2, roi: rois.ship, w: shipObj.w, rgba: shipObj.rgba, z: shipObj.zFill });
      }

      const camLayerKey = `land|${targetCam}|${compKey}|${L.bg?1:0}${L.wetness?1:0}${L.w4?1:0}${L.shadow?1:0}${L.water?1:0}${L.ship?1:0}${L.worker?1:0}${L.crate?1:0}${r2On?1:0}`;
      const putMs = compositeCanvas2D(targetCam, camLayerKey, st, plateU8, plateLin, rois, L, deckObj, r2ShdObj, waterObj, actList, state.scheduleMode !== "C");
      const tEnd = performance.now();

      if (frameStats.lookaheadHit) telemetry.lookaheadHits += 1; else telemetry.foregroundMisses += 1;
      state.lastCommittedCamera = targetCam;
      state.lastCommittedFrame = targetFrame;
      state.lastRenderMs = Number((tEnd - t0).toFixed(2));
      telemetry.lastPhaseMs = {
        packFetchMs: Number(frameStats.packFetchMs.toFixed(2)),
        packUnpackMs: Number(frameStats.packUnpackMs.toFixed(3)),
        decodeReadyMs: Number((tDecEnd - t0).toFixed(2)),
        compositeMs: Number(((tEnd - tDecEnd) - putMs).toFixed(2)),
        putImageMs: Number(putMs.toFixed(2)),
        glUploadMs: 0, glPass1Ms: 0, glDrawSubmitMs: 0, glFenceMs: 0,
        totalCommitMs: Number((tEnd - t0).toFixed(2)),
        fromLookaheadHit: frameStats.lookaheadHit,
      };
      evictCaches();
      if (onHudUpdate) onHudUpdate();
      return true;
    }

    // =========================================================================
    // INTERACTIVE CONTROLS & REAL-TIME LOOP (Dual-Ecosystem Land 4-Cam/E8 + G1 Ocean)
    // =========================================================================
    let playTimer = null;
    function stopPlay() {
      state.playing = false;
      if (playTimer) { clearTimeout(playTimer); playTimer = null; }
      validStreamEpoch = ++navEpoch;
      closeAndCancelAsyncBitmaps(validStreamEpoch, null, 0, 0, null);
      if (onHudUpdate) onHudUpdate();
    }

    async function clearAllCaches() {
      stopPlay();
      closeAndCancelAsyncBitmaps(++navEpoch, null, 0, 0, null);
      validStreamEpoch = navEpoch;
      releaseLandCache();
      releaseOceanCache();
      failedPacks.clear();
      failedE7Packs.clear();
      dirtyCanvasKey = null;
      glDirtyKey = null;
      seenPackIds.clear(); packFetchCounts.clear();
      seenE7PackIds.clear(); e7PackFetchCounts.clear();
      telemetry.packFetchLog.length = 0;
      telemetry.e7PackFetchLog.length = 0;
      updateMemoryTelemetry();
    }

    // M7 Goal 3: Dual-Ecosystem Hot-Switch ("land" <-> "ocean") with strict 0 B reclamation of non-active ecosystem
    // while preserving ALL Land outdoor clocks (dryTimeMin / w4Age / w4Maint / role2Enabled) and event counts!
    async function setEcosystem(nextEco) {
      const target = (nextEco === "ocean" || nextEco === "g1") ? "ocean" : "land";
      const t0 = performance.now();
      stopPlay();
      const prevEco = state.ecosystem;
      if (prevEco !== target) {
        releaseEcosystemCache(prevEco);
        state.ecosystem = target;
        dirtyCanvasKey = null;
        glDirtyKey = null;
      }
      await renderFrame(false);
      state.lastSwitchMs = Number((performance.now() - t0).toFixed(2));
      if (onHudUpdate) onHudUpdate();
      return true;
    }

    async function setOceanFrame(f, optsStep) {
      const target = Math.max(G1_MIN, Math.min(G1_MAX, Number(f)));
      const prevEco = state.ecosystem;
      const prevF = state.oceanFrame;
      if (prevEco !== "ocean") {
        releaseEcosystemCache("land");
        state.ecosystem = "ocean";
        dirtyCanvasKey = null;
        glDirtyKey = null;
      }
      const isForward = (optsStep && typeof optsStep.isForward === "boolean") ? optsStep.isForward : (target > prevF);
      const isSeq = (optsStep && typeof optsStep.streamContinue === "boolean") ? optsStep.streamContinue : (prevEco === "ocean" && target === prevF + 1);
      if (target !== prevF) state.lastDirection = isForward ? 1 : -1;
      state.oceanFrame = target;
      evaluateOceanDockEvent(target, isForward);
      return await renderFrame(isSeq);
    }

    async function setWorldFrame(f, optsStep) {
      if (state.ecosystem !== "land") {
        releaseEcosystemCache("ocean");
        state.ecosystem = "land";
        dirtyCanvasKey = null;
        glDirtyKey = null;
      }
      const target = Math.max(F_MIN, Math.min(F_MAX, Number(f)));
      const prevF = state.worldFrame;
      const prevCam = state.camera;
      const isForward = (optsStep && typeof optsStep.isForward === "boolean") ? optsStep.isForward : (target > prevF);
      const isSeq = (optsStep && typeof optsStep.streamContinue === "boolean") ? optsStep.streamContinue : (target === prevF + 1);
      if (target !== prevF) state.lastDirection = isForward ? 1 : -1;
      state.worldFrame = target;
      if (!state.manualCamera && !(optsStep && optsStep.keepCamera)) {
        if (state.cutId === "L3_to_L4") {
          state.camera = "Cam_E0_Work";
          if (target >= 114 && target <= 161) state.l3ToL4SeqIdx = target - 114;
        } else {
          state.camera = getCutCamera(state.cutId, target);
        }
      }
      if (prevCam === "Cam_M4_Shelter" && state.camera !== "Cam_M4_Shelter") releaseShelterCache();
      if (prevCam === "Cam_L4_Warehouse" && state.camera !== "Cam_L4_Warehouse") releaseL4Cache();
      evaluateShipmentEvent(target, isForward);
      return await renderFrame(isSeq && prevCam === state.camera);
    }

    async function setL4Frame(f, optsStep) {
      if (state.ecosystem !== "land") {
        releaseEcosystemCache("ocean");
        state.ecosystem = "land";
        dirtyCanvasKey = null;
        glDirtyKey = null;
      }
      const target = Math.max(L4_MIN, Math.min(L4_MAX, Number(f)));
      const prevF = state.l4Frame;
      const prevCam = state.camera;
      const isForward = (optsStep && typeof optsStep.isForward === "boolean") ? optsStep.isForward : (target > prevF);
      const isSeq = (optsStep && typeof optsStep.streamContinue === "boolean") ? optsStep.streamContinue : (prevCam === "Cam_L4_Warehouse" && target === prevF + 1);
      if (target !== prevF) state.lastDirection = isForward ? 1 : -1;
      state.l4Frame = target;
      if (state.cutId === "L3_to_L4") state.l3ToL4SeqIdx = 48 + target;
      if (prevCam === "Cam_M4_Shelter") releaseShelterCache();
      state.camera = "Cam_L4_Warehouse";
      if (optsStep && optsStep.manual === true) state.manualCamera = true;
      evaluateWarehouseStoreEvent(target, isForward);
      return await renderFrame(isSeq);
    }

    async function setSequenceIndex(seqIdx, optsStep) {
      if (state.ecosystem !== "land") {
        releaseEcosystemCache("ocean");
        state.ecosystem = "land";
        dirtyCanvasKey = null;
        glDirtyKey = null;
      }
      const targetSeq = Math.max(0, Math.min(107, Number(seqIdx) | 0));
      const prevSeq = state.l3ToL4SeqIdx;
      const prevCam = state.camera;
      const isForward = (optsStep && typeof optsStep.isForward === "boolean") ? optsStep.isForward : (targetSeq > prevSeq);
      const isSeq = (optsStep && typeof optsStep.streamContinue === "boolean") ? optsStep.streamContinue : (targetSeq === prevSeq + 1);
      if (targetSeq !== prevSeq) state.lastDirection = isForward ? 1 : -1;
      const r = resolveL3ToL4Seq(targetSeq);
      state.l3ToL4SeqIdx = targetSeq;
      state.camera = r.camera;
      state.worldFrame = r.worldFrame;
      state.l4Frame = r.l4Frame;
      if (prevCam === "Cam_M4_Shelter" && r.camera !== "Cam_M4_Shelter") releaseShelterCache();
      if (prevCam === "Cam_L4_Warehouse" && r.camera !== "Cam_L4_Warehouse") releaseL4Cache();
      if (r.camera === "Cam_E0_Work") {
        evaluateShipmentEvent(r.worldFrame, isForward);
      } else {
        evaluateWarehouseStoreEvent(r.l4Frame, isForward);
      }
      return await renderFrame(isSeq && prevCam === r.camera);
    }

    async function setCamera(cam, manual) {
      const t0 = performance.now();
      if (cam === "Cam_G1_OceanHarbor") return await setEcosystem("ocean");
      if (state.ecosystem !== "land") {
        releaseEcosystemCache("ocean");
        state.ecosystem = "land";
        dirtyCanvasKey = null;
        glDirtyKey = null;
      }
      if (cam === "Cam_M4_Shelter" && !isShelterAllowedAt(state.worldFrame)) {
        telemetry.shelterBlockedOutOfRangeCount += 1;
        state.camera = getCutCamera(state.cutId === "L3_to_L4" ? "B_tail_work" : state.cutId, state.worldFrame);
        if (state.camera === "Cam_M4_Shelter") state.camera = "Cam_E0_Work";
        state.manualCamera = false;
        dirtyCanvasKey = null;
        clearBothCanvases();
        releaseShelterCache();
        await renderFrame(false);
        return false;
      }
      const prevCam = state.camera;
      state.camera = cam;
      state.manualCamera = manual !== false;
      if (prevCam === "Cam_M4_Shelter" && cam !== "Cam_M4_Shelter") releaseShelterCache();
      if (prevCam === "Cam_L4_Warehouse" && cam !== "Cam_L4_Warehouse") releaseL4Cache();
      await renderFrame(false);
      state.lastSwitchMs = Number((performance.now() - t0).toFixed(2));
      if (onHudUpdate) onHudUpdate();
      return true;
    }

    async function setCut(cutId) {
      if (!CFG.cuts[cutId]) return false;
      stopPlay();
      if (state.ecosystem !== "land") {
        releaseEcosystemCache("ocean");
        state.ecosystem = "land";
        dirtyCanvasKey = null;
        glDirtyKey = null;
      }
      const prevCam = state.camera;
      state.cutId = cutId;
      state.manualCamera = false;
      if (cutId === "L3_to_L4") {
        state.l3ToL4SeqIdx = 0;
        state.worldFrame = 114;
        state.l4Frame = 0;
        state.camera = "Cam_E0_Work";
      } else {
        state.camera = getCutCamera(cutId, state.worldFrame);
      }
      if (prevCam === "Cam_M4_Shelter" && state.camera !== "Cam_M4_Shelter") releaseShelterCache();
      if (prevCam === "Cam_L4_Warehouse" && state.camera !== "Cam_L4_Warehouse") releaseL4Cache();
      await renderFrame(false);
      return true;
    }

    // M7 Goal 2: E8-L4 Close-Up LOD (Tier A <-> Tier B) & Single-RGBA8 W5 Bronze B Controls
    async function setL4LodTier(tier) {
      state.l4LodTier = String(tier).toUpperCase() === "B" ? "B" : "A";
      dirtyCanvasKey = null;
      glDirtyKey = null;
      if (state.ecosystem === "land" && state.camera === "Cam_L4_Warehouse") await renderFrame(false);
      else if (onHudUpdate) onHudUpdate();
      return true;
    }

    async function setL4BronzeEnabled(on) {
      state.l4BronzeEnabled = !!on;
      if (!state.l4BronzeEnabled) {
        state.l4W5Enabled = false;
        state.l4W5Preset = "clean";
      } else if (!state.l4W5Enabled) {
        state.l4W5Preset = "bronze_clean";
      }
      dirtyCanvasKey = null;
      glDirtyKey = null;
      if (state.ecosystem === "land" && state.camera === "Cam_L4_Warehouse") await renderFrame(false);
      else if (onHudUpdate) onHudUpdate();
      return true;
    }

    async function setL4W5Enabled(on) {
      state.l4W5Enabled = !!on;
      if (state.l4W5Enabled) {
        state.l4BronzeEnabled = true;
        if (state.l4W5Dust <= 1e-6 && state.l4W5Damp <= 1e-6 && state.l4W5Age <= 1e-6) {
          state.l4W5Dust = 0.72;
          state.l4W5Damp = 0.72;
          state.l4W5Age = 0.94;
          state.l4W5EnableB = true;
          state.l4W5Maint = 0.0;
          state.l4W5Preset = "stateC_RGB";
        } else {
          state.l4W5Preset = state.l4W5EnableB ? "stateC_RGB" : "stateC_Boff";
        }
      } else {
        state.l4W5Preset = state.l4BronzeEnabled ? "bronze_clean" : "clean";
      }
      dirtyCanvasKey = null;
      glDirtyKey = null;
      if (state.ecosystem === "land" && state.camera === "Cam_L4_Warehouse") await renderFrame(false);
      else if (onHudUpdate) onHudUpdate();
      return true;
    }

    async function setL4W5EnableB(on) {
      state.l4W5EnableB = !!on;
      if (state.l4W5Enabled) {
        state.l4W5Preset = (state.l4W5Maint > 1e-4) ? "custom" : (state.l4W5EnableB ? (state.l4W5Dust > 1e-4 ? "stateC_RGB" : "stateC_Bonly") : "stateC_Boff");
      }
      dirtyCanvasKey = null;
      glDirtyKey = null;
      if (state.ecosystem === "land" && state.camera === "Cam_L4_Warehouse") await renderFrame(false);
      else if (onHudUpdate) onHudUpdate();
      return true;
    }

    async function setL4W5Maint(v) {
      state.l4W5Maint = Math.max(0, Math.min(0.75, Number(v)));
      if (state.l4W5Enabled) state.l4W5Preset = "custom";
      dirtyCanvasKey = null;
      glDirtyKey = null;
      if (state.ecosystem === "land" && state.camera === "Cam_L4_Warehouse") await renderFrame(false);
      else if (onHudUpdate) onHudUpdate();
      return true;
    }

    async function setL4E8Preset(presetId) {
      const p = E8_CFG.presets[presetId];
      if (!p) return false;
      state.l4W5Preset = presetId;
      state.l4BronzeEnabled = !!p.bronzeEnabled;
      state.l4W5Enabled = !!p.w5Enabled;
      state.l4W5EnableB = !!p.enableB;
      state.l4W5Dust = Number(p.dustLoad);
      state.l4W5Damp = Number(p.dampLoad);
      state.l4W5Age = Number(p.metalAge);
      state.l4W5Maint = Number(p.maintenance);
      dirtyCanvasKey = null;
      glDirtyKey = null;
      if (state.ecosystem === "land" && state.camera === "Cam_L4_Warehouse") await renderFrame(false);
      else if (onHudUpdate) onHudUpdate();
      return true;
    }

    async function setL4E8State(patch) {
      if (!patch) return false;
      if (patch.preset && E8_CFG.presets[patch.preset]) {
        const p = E8_CFG.presets[patch.preset];
        state.l4W5Preset = patch.preset;
        state.l4BronzeEnabled = !!p.bronzeEnabled;
        state.l4W5Enabled = !!p.w5Enabled;
        state.l4W5EnableB = !!p.enableB;
        state.l4W5Dust = Number(p.dustLoad);
        state.l4W5Damp = Number(p.dampLoad);
        state.l4W5Age = Number(p.metalAge);
        state.l4W5Maint = Number(p.maintenance);
      }
      if (patch.lodTier !== undefined) state.l4LodTier = String(patch.lodTier).toUpperCase() === "B" ? "B" : "A";
      if (patch.bronzeEnabled !== undefined) state.l4BronzeEnabled = !!patch.bronzeEnabled;
      if (patch.w5Enabled !== undefined) state.l4W5Enabled = !!patch.w5Enabled;
      if (patch.enableB !== undefined) state.l4W5EnableB = !!patch.enableB;
      if (patch.dustLoad !== undefined) state.l4W5Dust = Math.max(0, Math.min(1, Number(patch.dustLoad)));
      if (patch.dampLoad !== undefined) state.l4W5Damp = Math.max(0, Math.min(1, Number(patch.dampLoad)));
      if (patch.metalAge !== undefined) state.l4W5Age = Math.max(0, Math.min(1, Number(patch.metalAge)));
      if (patch.maintenance !== undefined) state.l4W5Maint = Math.max(0, Math.min(0.75, Number(patch.maintenance)));
      dirtyCanvasKey = null;
      glDirtyKey = null;
      if (state.ecosystem === "land" && state.camera === "Cam_L4_Warehouse") await renderFrame(false);
      else if (onHudUpdate) onHudUpdate();
      return true;
    }

    async function setRenderer(rend) {
      if (rend === "webgl2" && !webgl2Available) return false;
      if (rend !== "canvas2d" && rend !== "webgl2") return false;
      state.renderer = rend;
      state.rendererPolicy = rend;
      dirtyCanvasKey = null;
      glDirtyKey = null;
      await renderFrame(false);
      return true;
    }

    async function setScheduleMode(mode) {
      state.scheduleMode = mode === "C" ? "C" : "D+";
      await clearAllCaches();
      await renderFrame(false);
      return true;
    }

    async function setWeatherPreset(presetId) {
      const p = presetMap.get(presetId);
      if (!p) return false;
      state.weatherPreset = p.id;
      state.wetEnabled = !!p.enabled;
      state.rainWetness = Number(p.rain_wetness);
      state.dryTimeMin = Number(p.dry_time_min);
      dirtyCanvasKey = null;
      await renderFrame(false);
      return true;
    }

    async function setDryTimeMin(mins) {
      state.weatherPreset = "custom";
      state.wetEnabled = true;
      state.rainWetness = 1.0;
      state.dryTimeMin = Math.max(0, Math.min(90, Number(mins)));
      dirtyCanvasKey = null;
      await renderFrame(false);
      return true;
    }

    async function setM1SyncedMask(on) {
      state.m1SyncedMask = !!on;
      dirtyCanvasKey = null;
      await renderFrame(false);
      return true;
    }

    async function setW4Preset(presetId) {
      const p = w4Presets[presetId];
      if (!p) return false;
      state.w4Preset = presetId;
      state.w4Enabled = !!p.enabled;
      state.w4Age = Number(p.age);
      state.w4Maint = Number(p.maintenance);
      // Sync shared rain clock per W4 preset definition without altering Role 2
      state.dryTimeMin = Number(p.dry_time_min);
      state.rainWetness = Number(p.rain_wetness);
      if (p.ground_preset_sync && presetMap.has(p.ground_preset_sync)) {
        const gp = presetMap.get(p.ground_preset_sync);
        state.weatherPreset = gp.id;
        state.wetEnabled = !!gp.enabled;
      }
      dirtyCanvasKey = null;
      await renderFrame(false);
      return true;
    }

    async function setW4Enabled(on) {
      state.w4Enabled = !!on;
      if (!state.w4Enabled) {
        state.w4Preset = "T0_Clean_Dry";
      } else if (state.w4Age <= 1e-6 && !(state.rainWetness > 1e-6 && state.dryTimeMin < 90.0)) {
        state.w4Age = 0.88;
        state.w4Maint = 0.0;
        state.w4Preset = "T2_Aged_Dry";
      } else if (state.w4Preset === "T0_Clean_Dry") {
        state.w4Preset = "custom";
      }
      dirtyCanvasKey = null;
      await renderFrame(false);
      return true;
    }

    async function setW4Age(v) {
      state.w4Age = Math.max(0, Math.min(1, Number(v)));
      state.w4Enabled = state.w4Age > 1e-6 || (state.w4Enabled && state.rainWetness > 1e-6 && state.dryTimeMin < 90.0);
      state.w4Preset = state.w4Enabled ? "custom" : "T0_Clean_Dry";
      dirtyCanvasKey = null;
      await renderFrame(false);
      return true;
    }

    async function setW4Maint(v) {
      state.w4Maint = Math.max(0, Math.min(1, Number(v)));
      if (state.w4Enabled) state.w4Preset = "custom";
      dirtyCanvasKey = null;
      await renderFrame(false);
      return true;
    }

    async function setRole2Enabled(on) {
      state.role2Enabled = !!on;
      dirtyCanvasKey = null;
      await renderFrame(false);
      return true;
    }

    async function setTier(tierId) {
      const t = CFG.tiers[tierId];
      if (!t) return false;
      const gp = presetMap.get(t.weatherPreset);
      state.weatherPreset = gp.id;
      state.wetEnabled = !!gp.enabled;
      state.rainWetness = Number(gp.rain_wetness);
      state.dryTimeMin = Number(gp.dry_time_min);
      const wp = w4Presets[t.w4Preset];
      state.w4Enabled = !!t.w4Enabled;
      state.w4Preset = t.w4Preset;
      state.w4Age = t.w4Enabled ? Number(wp.age) : 0;
      state.w4Maint = t.w4Enabled ? Number(wp.maintenance) : 0;
      state.role2Enabled = !!t.role2Enabled;
      dirtyCanvasKey = null;
      await renderFrame(false);
      return true;
    }

    async function setSample(sampleId) {
      const g = evalSampleGate(true, sampleId);
      state.buildState = g.sampleId;
      state.gateAllowed = g.allowed;
      state.gateVerdict = g.verdict;
      state.gateReason = g.reason;
      state.simDispatch = g.simDispatch;
      dirtyCanvasKey = null;
      glDirtyKey = null;
      if (!g.allowed) stopPlay();
      await renderFrame(false);
      return g.allowed;
    }

    async function replayFromStart() {
      stopPlay();
      if (state.ecosystem === "ocean") {
        state.oceanPodDockedCount = 0;
        state.oceanPodDockedArmed = true;
        state.oceanFrame = G1_MIN;
        state.lastDirection = 1;
        await renderFrame(false);
        return;
      }
      if (state.cutId === "L3_to_L4" && !state.manualCamera) {
        const prevCam = state.camera;
        state.shipmentCount = 0;
        state.shipmentArmed = true;
        state.warehouseStoredCount = 0;
        state.warehouseStoredArmed = true;
        state.l3ToL4SeqIdx = 0;
        state.worldFrame = 114;
        state.l4Frame = 0;
        state.lastDirection = 1;
        state.camera = "Cam_E0_Work";
        if (prevCam === "Cam_L4_Warehouse") releaseL4Cache();
        await renderFrame(false);
        return;
      }
      if (state.camera === "Cam_L4_Warehouse") {
        state.warehouseStoredCount = 0;
        state.warehouseStoredArmed = true;
        state.l4Frame = L4_MIN;
        state.lastDirection = 1;
        await renderFrame(false);
        return;
      }
      state.shipmentCount = 0;
      state.shipmentArmed = true;
      state.worldFrame = F_MIN;
      state.lastDirection = 1;
      if (!state.manualCamera) state.camera = getCutCamera(state.cutId, F_MIN);
      await renderFrame(false);
    }

    function startPlay() {
      if (!state.gateAllowed || state.playing) return;
      state.playing = true;
      const slotMs = 1000 / CFG.fps;

      // Mode 0: G1 Deep-Sea Ocean Harbor 60f (2.50s)
      if (state.ecosystem === "ocean") {
        if (state.oceanFrame >= G1_MAX) {
          state.oceanFrame = G1_MIN;
          state.oceanPodDockedCount = 0;
          state.oceanPodDockedArmed = true;
        }
        const startWall = performance.now() - (state.oceanFrame - G1_MIN) * slotMs;
        const stepOcean = async () => {
          if (!state.playing) return;
          const curF = state.oceanFrame;
          await setOceanFrame(curF, { streamContinue: curF > G1_MIN, isForward: curF > G1_MIN });
          if (!state.playing) return;
          if (curF >= G1_MAX) { stopPlay(); return; }
          const elapsed = performance.now() - startWall;
          const nextSlot = G1_MIN + Math.floor(elapsed / slotMs);
          let nextF = curF + 1;
          if (nextSlot > curF + 1) {
            nextF = Math.min(G1_MAX, nextSlot);
            if (curF < 8 && nextF > 8) nextF = 8;                // f008 ID=52 coral arch peak
            else if (curF < G1_DOCK_F && nextF > G1_DOCK_F) nextF = G1_DOCK_F; // f038 pod dock single-fire
          }
          state.oceanFrame = nextF;
          const wait = Math.max(0, (nextF - G1_MIN) * slotMs - (performance.now() - startWall));
          playTimer = setTimeout(stepOcean, wait);
        };
        stepOcean();
        if (onHudUpdate) onHudUpdate();
        return;
      }

      // Mode 1: Continuous L3 -> L4 sequence (108f / 4.50s: Work f114-161 -> L4 f000-059)
      if (state.cutId === "L3_to_L4" && !state.manualCamera) {
        if (state.l3ToL4SeqIdx >= 107) {
          const prevCam = state.camera;
          state.l3ToL4SeqIdx = 0;
          state.worldFrame = 114;
          state.l4Frame = 0;
          state.camera = "Cam_E0_Work";
          state.shipmentCount = 0;
          state.shipmentArmed = true;
          state.warehouseStoredCount = 0;
          state.warehouseStoredArmed = true;
          if (prevCam === "Cam_L4_Warehouse") releaseL4Cache();
        }
        const startWall = performance.now() - state.l3ToL4SeqIdx * slotMs;
        const stepSeq = async () => {
          if (!state.playing) return;
          const curS = state.l3ToL4SeqIdx;
          await setSequenceIndex(curS, { streamContinue: curS > 0, isForward: curS > 0 });
          if (!state.playing) return;
          if (curS >= 107) { stopPlay(); return; }
          const elapsed = performance.now() - startWall;
          const nextSlot = Math.floor(elapsed / slotMs);
          let nextS = curS + 1;
          if (nextSlot > curS + 1) {
            nextS = Math.min(107, nextSlot);
            if (curS < 22 && nextS > 22) nextS = 22;        // Work f136 landing
            else if (curS < 48 && nextS > 48) nextS = 48;   // L4 f000 transition
            else if (curS < 51 && nextS > 51) nextS = 51;   // L4 f003 pillar occlusion peak
            else if (curS < 86 && nextS > 86) nextS = 86;   // L4 f038 warehouseStoredCount=1
          }
          state.l3ToL4SeqIdx = nextS;
          const wait = Math.max(0, nextS * slotMs - (performance.now() - startWall));
          playTimer = setTimeout(stepSeq, wait);
        };
        stepSeq();
        if (onHudUpdate) onHudUpdate();
        return;
      }

      // Mode 2: Manual Cam_L4_Warehouse standalone 60f (2.50s)
      if (state.camera === "Cam_L4_Warehouse") {
        if (state.l4Frame >= L4_MAX) {
          state.l4Frame = L4_MIN;
          state.warehouseStoredCount = 0;
          state.warehouseStoredArmed = true;
        }
        const startWall = performance.now() - (state.l4Frame - L4_MIN) * slotMs;
        const stepL4 = async () => {
          if (!state.playing) return;
          const curF = state.l4Frame;
          await setL4Frame(curF, { streamContinue: curF > L4_MIN, isForward: curF > L4_MIN });
          if (!state.playing) return;
          if (curF >= L4_MAX) { stopPlay(); return; }
          const elapsed = performance.now() - startWall;
          const nextSlot = L4_MIN + Math.floor(elapsed / slotMs);
          let nextF = curF + 1;
          if (nextSlot > curF + 1) {
            nextF = Math.min(L4_MAX, nextSlot);
            if (curF < 3 && nextF > 3) nextF = 3;
            else if (curF < L4_STORE_F && nextF > L4_STORE_F) nextF = L4_STORE_F;
          }
          state.l4Frame = nextF;
          const wait = Math.max(0, (nextF - L4_MIN) * slotMs - (performance.now() - startWall));
          playTimer = setTimeout(stepL4, wait);
        };
        stepL4();
        if (onHudUpdate) onHudUpdate();
        return;
      }

      // Mode 3: Outdoor 102f timeline (B_tail_work / Cut_B2 / Cut_A)
      if (state.worldFrame >= F_MAX) {
        state.worldFrame = F_MIN;
        state.shipmentCount = 0;
        state.shipmentArmed = true;
      }
      const startWall = performance.now() - (state.worldFrame - F_MIN) * slotMs;
      const step = async () => {
        if (!state.playing) return;
        const curF = state.worldFrame;
        const cam = state.manualCamera ? state.camera : getCutCamera(state.cutId, curF);
        const cut = state.camera !== cam;
        state.camera = cam;
        await setWorldFrame(curF, { streamContinue: !cut && curF > F_MIN, isForward: curF > F_MIN });
        if (!state.playing) return;
        if (curF >= F_MAX) { stopPlay(); return; }
        const elapsed = performance.now() - startWall;
        const nextSlot = F_MIN + Math.floor(elapsed / slotMs);
        let nextF = curF + 1;
        if (nextSlot > curF + 1) {
          nextF = Math.min(F_MAX, nextSlot);
          if (curF < 96 && nextF > 96) nextF = 96;
          else if (curF < LANDING_F && nextF > LANDING_F) nextF = LANDING_F;
          else if (state.cutId === "Cut_B2" && curF < 144 && nextF > 144) nextF = 144;
        }
        state.worldFrame = nextF;
        const wait = Math.max(0, (nextF - F_MIN) * slotMs - (performance.now() - startWall));
        playTimer = setTimeout(step, wait);
      };
      step();
      if (onHudUpdate) onHudUpdate();
    }

    function getActiveCanvasPixels() {
      if (state.renderer === "webgl2" && webgl2Available) {
        const raw = new Uint8Array(IMG_W * IMG_H * 4);
        gl.bindFramebuffer(gl.FRAMEBUFFER, null);
        gl.readPixels(0, 0, IMG_W, IMG_H, gl.RGBA, gl.UNSIGNED_BYTE, raw);
        const out = new Uint8ClampedArray(IMG_W * IMG_H * 4);
        const rowB = IMG_W * 4;
        for (let y = 0; y < IMG_H; y++) {
          out.set(raw.subarray((IMG_H - 1 - y) * rowB, (IMG_H - y) * rowB), y * rowB);
        }
        return out;
      }
      return ctx2d.getImageData(0, 0, IMG_W, IMG_H).data;
    }

    function getActiveCanvasDataURL() {
      return (state.renderer === "webgl2" && webgl2Available)
        ? canvasGl.toDataURL("image/png")
        : canvas2d.toDataURL("image/png");
    }

    // =========================================================================
    // UPGRADED REAL-DEVICE HARDWARE GPU ONE-CLICK BENCHMARK (L3 / L4-E8 / G1-Ocean!)
    // Explicitly outputs maxTextureUnits, 5-pass samplersPerPass (3/6/14/7/5),
    // d3d11TextureRedlinePass, packDuplicateFetchCount=0, readerGlReadPixelsCount=0,
    // & L4/Ocean 0 B full cache reclamation!
    // =========================================================================
    async function runSelfBenchmark(onProgress, benchOpts) {
      stopPlay();
      const rawSel = (benchOpts && Array.isArray(benchOpts.cases) && benchOpts.cases.length)
        ? benchOpts.cases
        : ((benchOpts && Array.isArray(benchOpts.tiers) && benchOpts.tiers.length) ? benchOpts.tiers : ["L3_packed", "L4_E8_60f", "G1_Ocean_60f"]);
      const alias = { L3: "L3_packed", L4: "L4_E8_60f", "L4-E8": "L4_E8_60f", L4_60f: "L4_E8_60f", G1: "G1_Ocean_60f", "G1-Ocean": "G1_Ocean_60f" };
      const validSet = new Set(["L0", "L3_packed", "L4_E8_60f", "G1_Ocean_60f"]);
      const selCases = rawSel.map((c) => alias[c] || c).filter((c) => validSet.has(c));
      if (!selCases.length) selCases.push("L3_packed", "L4_E8_60f", "G1_Ocean_60f");

      const pctOf = (arr, q) => {
        if (!arr.length) return 0;
        const s = arr.slice().sort((a, b) => a - b);
        return Number(s[Math.min(s.length - 1, Math.floor(s.length * q))].toFixed(2));
      };
      const origState = {
        ecosystem: state.ecosystem, cutId: state.cutId, manualCamera: state.manualCamera, camera: state.camera,
        renderer: state.renderer, scheduleMode: state.scheduleMode,
        e7PackEnabled: state.e7PackEnabled, batchReadEnabled: state.batchReadEnabled, imgDecEnabled: state.imgDecEnabled,
        weatherPreset: state.weatherPreset, wetEnabled: state.wetEnabled,
        rainWetness: state.rainWetness, dryTimeMin: state.dryTimeMin,
        w4Enabled: state.w4Enabled, w4Preset: state.w4Preset, w4Age: state.w4Age, w4Maint: state.w4Maint,
        role2Enabled: state.role2Enabled, worldFrame: state.worldFrame,
        l4Frame: state.l4Frame, l3ToL4SeqIdx: state.l3ToL4SeqIdx, oceanFrame: state.oceanFrame,
        l4LodTier: state.l4LodTier, l4BronzeEnabled: state.l4BronzeEnabled, l4W5Enabled: state.l4W5Enabled,
        l4W5EnableB: state.l4W5EnableB, l4W5Dust: state.l4W5Dust, l4W5Damp: state.l4W5Damp,
        l4W5Age: state.l4W5Age, l4W5Maint: state.l4W5Maint, l4W5Preset: state.l4W5Preset,
        lastDirection: state.lastDirection, shipmentCount: state.shipmentCount, shipmentArmed: state.shipmentArmed,
        warehouseStoredCount: state.warehouseStoredCount, warehouseStoredArmed: state.warehouseStoredArmed,
        oceanPodDockedCount: state.oceanPodDockedCount, oceanPodDockedArmed: state.oceanPodDockedArmed,
      };
      const resetBenchCounters = () => {
        telemetry.networkRequestsTotal = 0;
        telemetry.networkBytesTotal = 0;
        telemetry.landNetworkRequests = 0;
        telemetry.landNetworkBytes = 0;
        telemetry.oceanNetworkRequests = 0;
        telemetry.oceanNetworkBytes = 0;
        telemetry.cpuDecodedBytesPeak = 0;
        telemetry.inFlightStagingBytesPeak = 0;
        telemetry.packBufferBytesPeak = 0;
        telemetry.e7PackBufferBytesPeak = 0;
        telemetry.simultaneousCpuMemoryBytesPeak = 0;
        telemetry.gpuTextureBytesPeak = 0;
        telemetry.simultaneousTotalMemoryBytesPeak = 0;
        telemetry.shelterResidentPeakBytes = 0;
        telemetry.l4ResidentPeakBytes = 0;
        telemetry.landResidentPeakBytes = 0;
        telemetry.oceanResidentPeakBytes = 0;
        telemetry.l4NetworkRequests = 0;
        telemetry.l4NetworkBytes = 0;
        telemetry.e8NetworkRequests = 0;
        telemetry.e8NetworkBytes = 0;
        telemetry.packFetchCount = 0;
        telemetry.packDuplicateFetchCount = 0;
        telemetry.packDuplicateBytes = 0;
        telemetry.packFallbackCount = 0;
        telemetry.e7PackFetchCount = 0;
        telemetry.e7PackDuplicateFetchCount = 0;
        telemetry.e7PackFallbackCount = 0;
        telemetry.readerGlReadPixelsCount = 0;
        telemetry.readerGlBatchedReadPixelsCount = 0;
        telemetry.readerGlBatchedItemsTotal = 0;
        telemetry.imageDecoderCount = 0;
      };
      const applyTierSilent = (tierId) => {
        const t = CFG.tiers[tierId];
        const gp = presetMap.get(t.weatherPreset);
        state.weatherPreset = gp.id; state.wetEnabled = !!gp.enabled;
        state.rainWetness = Number(gp.rain_wetness); state.dryTimeMin = Number(gp.dry_time_min);
        const wp = w4Presets[t.w4Preset];
        state.w4Enabled = !!t.w4Enabled; state.w4Preset = t.w4Preset;
        state.w4Age = t.w4Enabled ? Number(wp.age) : 0; state.w4Maint = t.w4Enabled ? Number(wp.maintenance) : 0;
        state.role2Enabled = !!t.role2Enabled;
      };

      const renderers = webgl2Available ? ["canvas2d", "webgl2"] : ["canvas2d"];
      const cases = [];
      for (const r of renderers) for (const cid of selCases) cases.push({ renderer: r, caseId: cid });

      const results = [];
      const SLOT = 1000 / CFG.fps;
      for (let idx = 0; idx < cases.length; idx++) {
        const c = cases[idx];
        if (onProgress) onProgress(`运行 ${idx + 1}/${cases.length}: ${c.renderer} · ${c.caseId}...`);
        await clearAllCaches();
        resetBenchCounters();
        state.scheduleMode = "D+";
        state.renderer = c.renderer;
        state.e7PackEnabled = true;
        state.batchReadEnabled = true;
        state.imgDecEnabled = hasImageDecoder;

        if (c.caseId === "G1_Ocean_60f") {
          // G1 Deep-Sea Ocean Harbor 60f (2.50s) Suite A + Suite B + Ecosystem Reclamation audit
          const resetOceanStart = () => {
            state.ecosystem = "ocean";
            state.oceanFrame = G1_MIN;
            state.lastDirection = 1;
            state.lastCommittedCamera = null;
            state.lastCommittedFrame = null;
            state.oceanPodDockedCount = 0;
            state.oceanPodDockedArmed = true;
          };
          resetOceanStart();

          const commits = [], decs = [], comps = [], ups = [], draws = [], fences = [];
          const t0A = performance.now();
          for (let f = G1_MIN; f <= G1_MAX; f++) {
            const tf0 = performance.now();
            await setOceanFrame(f, { streamContinue: f > G1_MIN, isForward: f > G1_MIN });
            const dt = performance.now() - tf0;
            const ph = telemetry.lastPhaseMs;
            if (f > G1_MIN) {
              commits.push(dt); decs.push(ph.decodeReadyMs); comps.push(ph.compositeMs);
              ups.push(ph.glUploadMs); draws.push(ph.glDrawSubmitMs); fences.push(ph.glFenceMs);
            }
          }
          const wallA = Number((performance.now() - t0A).toFixed(2));
          const suiteAMem = {
            cpuSimPeak: Number((telemetry.simultaneousCpuMemoryBytesPeak / 1048576).toFixed(2)),
            gpuTexPeak: Number((telemetry.gpuTextureBytesPeak / 1048576).toFixed(2)),
            totalSimPeak: Number((telemetry.simultaneousTotalMemoryBytesPeak / 1048576).toFixed(2)),
            oceanResidentPeakMiB: Number((telemetry.oceanResidentPeakBytes / 1048576).toFixed(2)),
          };
          const suiteAStats = {
            oceanNetworkRequests: telemetry.oceanNetworkRequests,
            oceanNetworkBytes: telemetry.oceanNetworkBytes,
            landNetworkBytes: telemetry.landNetworkBytes,
            readerGlReadPixelsCount: telemetry.readerGlReadPixelsCount,
            oceanPodDockedCount: state.oceanPodDockedCount,
          };

          await clearAllCaches();
          resetBenchCounters();
          resetOceanStart();

          const t0B = performance.now();
          let onTime = 0, late = 0, skipped = 0, rendered = 0, maxStall = 0, lastTs = t0B, last059 = null;
          let f = G1_MIN;
          while (f <= G1_MAX) {
            const deadline = t0B + (f - G1_MIN + 1) * SLOT;
            const tf0 = performance.now();
            await setOceanFrame(f, { streamContinue: f > G1_MIN, isForward: f > G1_MIN });
            const tc = performance.now();
            if (rendered > 0 && tc - lastTs > maxStall) maxStall = tc - lastTs;
            lastTs = tc; rendered += 1;
            if (tc <= deadline) onTime += 1; else late += 1;
            if (f === G1_MAX) { last059 = Number((tc - tf0).toFixed(2)); break; }
            const nextSlot = G1_MIN + Math.floor((tc - t0B) / SLOT);
            if (nextSlot > f + 1) {
              let tgt = Math.min(G1_MAX, nextSlot);
              if (f < 8 && tgt > 8) tgt = 8;
              else if (f < G1_DOCK_F && tgt > G1_DOCK_F) tgt = G1_DOCK_F;
              skipped += Math.max(0, tgt - (f + 1));
              f = tgt;
            } else if (nextSlot <= f) {
              const w = ((f + 1 - G1_MIN) * SLOT) - (tc - t0B);
              if (w > 1) await new Promise((r) => setTimeout(r, w));
              f += 1;
            } else { f += 1; }
          }
          releaseEcosystemCache("ocean");
          const oceanAfterRelease = telemetry.oceanResidentCpuBytes + telemetry.oceanResidentGpuBytes;
          results.push({
            renderer: c.renderer,
            caseId: c.caseId,
            ecosystem: "ocean",
            camera: "Cam_G1_OceanHarbor",
            frames: 60,
            suiteA_forced_60f: {
              wallMs: wallA,
              effectiveFps: Number((60000 / Math.max(1, wallA)).toFixed(2)),
              steadyCommitP50Ms: pctOf(commits, 0.5),
              steadyCommitP95Ms: pctOf(commits, 0.95),
              decodeP50Ms: pctOf(decs, 0.5),
              compositeP50Ms: pctOf(comps, 0.5),
              glUploadP50Ms: pctOf(ups, 0.5),
              glDrawSubmitP50Ms: pctOf(draws, 0.5),
              glFenceP50Ms: pctOf(fences, 0.5),
              ...suiteAStats,
            },
            suiteB_realtime_2500ms: {
              onTimePresented: onTime, latePresented: late, totalRendered: rendered,
              skippedFrames: skipped, repeatedSlots: skipped,
              maxStallMs: Number(maxStall.toFixed(2)), lastF059Ms: last059,
            },
            oceanResidentAfterReleaseBytes: oceanAfterRelease,
            memoryMiB: suiteAMem,
          });
          continue;
        }

        if (c.caseId === "L4_E8_60f") {
          // L4 Warehouse E8-L4 Tier B + 3.33% Bronze + W5 RGB 60f (2.50s) Suite A + Suite B + Reclamation audit
          const resetL4Start = () => {
            state.ecosystem = "land";
            state.manualCamera = true;
            state.camera = "Cam_L4_Warehouse";
            state.l4Frame = L4_MIN;
            state.l4LodTier = "B";
            state.l4BronzeEnabled = true;
            state.l4W5Enabled = true;
            state.l4W5EnableB = true;
            state.l4W5Dust = 0.72;
            state.l4W5Damp = 0.72;
            state.l4W5Age = 0.94;
            state.l4W5Maint = 0.0;
            state.l4W5Preset = "stateC_RGB";
            state.lastDirection = 1;
            state.lastCommittedCamera = null;
            state.lastCommittedFrame = null;
            state.warehouseStoredCount = 0;
            state.warehouseStoredArmed = true;
          };
          resetL4Start();

          const commits = [], decs = [], comps = [], ups = [], draws = [], fences = [];
          const t0A = performance.now();
          for (let f = L4_MIN; f <= L4_MAX; f++) {
            const tf0 = performance.now();
            await setL4Frame(f, { streamContinue: f > L4_MIN, isForward: f > L4_MIN });
            const dt = performance.now() - tf0;
            const ph = telemetry.lastPhaseMs;
            if (f > L4_MIN) {
              commits.push(dt); decs.push(ph.decodeReadyMs); comps.push(ph.compositeMs);
              ups.push(ph.glUploadMs); draws.push(ph.glDrawSubmitMs); fences.push(ph.glFenceMs);
            }
          }
          const wallA = Number((performance.now() - t0A).toFixed(2));
          const suiteAMem = {
            cpuSimPeak: Number((telemetry.simultaneousCpuMemoryBytesPeak / 1048576).toFixed(2)),
            gpuTexPeak: Number((telemetry.gpuTextureBytesPeak / 1048576).toFixed(2)),
            totalSimPeak: Number((telemetry.simultaneousTotalMemoryBytesPeak / 1048576).toFixed(2)),
            l4ResidentPeakMiB: Number((telemetry.l4ResidentPeakBytes / 1048576).toFixed(2)),
          };
          const suiteAStats = {
            l4NetworkRequests: telemetry.l4NetworkRequests,
            l4NetworkBytes: telemetry.l4NetworkBytes,
            e8NetworkRequests: telemetry.e8NetworkRequests,
            e8NetworkBytes: telemetry.e8NetworkBytes,
            oceanNetworkBytes: telemetry.oceanNetworkBytes,
            readerGlReadPixelsCount: telemetry.readerGlReadPixelsCount,
            warehouseStoredCount: state.warehouseStoredCount,
          };

          await clearAllCaches();
          resetBenchCounters();
          resetL4Start();

          const t0B = performance.now();
          let onTime = 0, late = 0, skipped = 0, rendered = 0, maxStall = 0, lastTs = t0B, last059 = null;
          let f = L4_MIN;
          while (f <= L4_MAX) {
            const deadline = t0B + (f - L4_MIN + 1) * SLOT;
            const tf0 = performance.now();
            await setL4Frame(f, { streamContinue: f > L4_MIN, isForward: f > L4_MIN });
            const tc = performance.now();
            if (rendered > 0 && tc - lastTs > maxStall) maxStall = tc - lastTs;
            lastTs = tc; rendered += 1;
            if (tc <= deadline) onTime += 1; else late += 1;
            if (f === L4_MAX) { last059 = Number((tc - tf0).toFixed(2)); break; }
            const nextSlot = L4_MIN + Math.floor((tc - t0B) / SLOT);
            if (nextSlot > f + 1) {
              let tgt = Math.min(L4_MAX, nextSlot);
              if (f < 3 && tgt > 3) tgt = 3;
              else if (f < L4_STORE_F && tgt > L4_STORE_F) tgt = L4_STORE_F;
              skipped += Math.max(0, tgt - (f + 1));
              f = tgt;
            } else if (nextSlot <= f) {
              const w = ((f + 1 - L4_MIN) * SLOT) - (tc - t0B);
              if (w > 1) await new Promise((r) => setTimeout(r, w));
              f += 1;
            } else { f += 1; }
          }
          releaseL4Cache();
          const l4AfterRelease = telemetry.l4ResidentCpuBytes + telemetry.l4ResidentGpuBytes;
          results.push({
            renderer: c.renderer,
            caseId: c.caseId,
            ecosystem: "land",
            camera: "Cam_L4_Warehouse",
            l4LodTier: "B",
            w5Preset: "stateC_RGB",
            frames: 60,
            suiteA_forced_60f: {
              wallMs: wallA,
              effectiveFps: Number((60000 / Math.max(1, wallA)).toFixed(2)),
              steadyCommitP50Ms: pctOf(commits, 0.5),
              steadyCommitP95Ms: pctOf(commits, 0.95),
              decodeP50Ms: pctOf(decs, 0.5),
              compositeP50Ms: pctOf(comps, 0.5),
              glUploadP50Ms: pctOf(ups, 0.5),
              glDrawSubmitP50Ms: pctOf(draws, 0.5),
              glFenceP50Ms: pctOf(fences, 0.5),
              ...suiteAStats,
            },
            suiteB_realtime_2500ms: {
              onTimePresented: onTime, latePresented: late, totalRendered: rendered,
              skippedFrames: skipped, repeatedSlots: skipped,
              maxStallMs: Number(maxStall.toFixed(2)), lastF059Ms: last059,
            },
            l4ResidentAfterReleaseBytes: l4AfterRelease,
            memoryMiB: suiteAMem,
          });
          continue;
        }

        // Outdoor Land B_tail_work 102f (L0 or L3_packed)
        const tierId = c.caseId === "L0" ? "L0" : "L3";
        state.ecosystem = "land";
        state.cutId = "B_tail_work"; state.manualCamera = false;
        applyTierSilent(tierId);
        const resetOutdoorStart = () => {
          state.ecosystem = "land";
          state.worldFrame = F_MIN;
          state.lastDirection = 1;
          state.camera = getCutCamera("B_tail_work", F_MIN);
          state.lastCommittedCamera = null;
          state.lastCommittedFrame = null;
          state.shipmentCount = 0;
          state.shipmentArmed = true;
        };
        resetOutdoorStart();

        const commits = [], decs = [], comps = [], ups = [], p1s = [], draws = [], fences = [];
        const t0A = performance.now();
        for (let f = F_MIN; f <= F_MAX; f++) {
          const cam = getCutCamera("B_tail_work", f);
          const cut = state.camera !== cam;
          state.camera = cam;
          const tf0 = performance.now();
          await setWorldFrame(f, { streamContinue: !cut && f > F_MIN, isForward: f > F_MIN });
          const dt = performance.now() - tf0;
          const ph = telemetry.lastPhaseMs;
          if (f > F_MIN) {
            commits.push(dt); decs.push(ph.decodeReadyMs); comps.push(ph.compositeMs);
            ups.push(ph.glUploadMs); p1s.push(ph.glPass1Ms); draws.push(ph.glDrawSubmitMs); fences.push(ph.glFenceMs);
          }
        }
        const wallA = Number((performance.now() - t0A).toFixed(2));
        const suiteAMem = {
          cpuSimPeak: Number((telemetry.simultaneousCpuMemoryBytesPeak / 1048576).toFixed(2)),
          gpuTexPeak: Number((telemetry.gpuTextureBytesPeak / 1048576).toFixed(2)),
          totalSimPeak: Number((telemetry.simultaneousTotalMemoryBytesPeak / 1048576).toFixed(2)),
        };
        const suiteAPackStats = {
          networkBytesTotal: telemetry.networkBytesTotal,
          packFetchCount: telemetry.packFetchCount,
          packDuplicateFetchCount: telemetry.packDuplicateFetchCount,
          packDuplicateBytes: telemetry.packDuplicateBytes,
          e7PackFetchCount: telemetry.e7PackFetchCount,
          e7PackDuplicateFetchCount: telemetry.e7PackDuplicateFetchCount,
          e7PackFallbackCount: telemetry.e7PackFallbackCount,
          readerGlReadPixelsCount: telemetry.readerGlReadPixelsCount,
          l4NetworkBytes: telemetry.l4NetworkBytes,
          oceanNetworkBytes: telemetry.oceanNetworkBytes,
        };

        await clearAllCaches();
        resetBenchCounters();
        resetOutdoorStart();

        const t0B = performance.now();
        let onTime = 0, late = 0, skipped = 0, rendered = 0, maxStall = 0, lastTs = t0B, cut096 = null, last161 = null;
        let f = F_MIN;
        while (f <= F_MAX) {
          const cam = getCutCamera("B_tail_work", f);
          const cut = state.camera !== cam;
          state.camera = cam;
          const deadline = t0B + (f - F_MIN + 1) * SLOT;
          const tf0 = performance.now();
          await setWorldFrame(f, { streamContinue: !cut && f > F_MIN, isForward: f > F_MIN });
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
            else if (f < LANDING_F && tgt > LANDING_F) tgt = LANDING_F;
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
          caseId: c.caseId,
          ecosystem: "land",
          tier: tierId,
          tierSpec: CFG.tiers[tierId],
          suiteA_forced_102f: {
            wallMs: wallA,
            effectiveFps: Number((102000 / Math.max(1, wallA)).toFixed(2)),
            steadyCommitP50Ms: pctOf(commits, 0.5),
            steadyCommitP95Ms: pctOf(commits, 0.95),
            decodeP50Ms: pctOf(decs, 0.5),
            compositeP50Ms: pctOf(comps, 0.5),
            glUploadP50Ms: pctOf(ups, 0.5),
            glPass1P50Ms: pctOf(p1s, 0.5),
            glDrawSubmitP50Ms: pctOf(draws, 0.5),
            glFenceP50Ms: pctOf(fences, 0.5),
            ...suiteAPackStats,
          },
          suiteB_realtime_4250ms: {
            onTimePresented: onTime, latePresented: late, totalRendered: rendered,
            skippedFrames: skipped, repeatedSlots: skipped,
            maxStallMs: Number(maxStall.toFixed(2)), cutF096Ms: cut096, lastF161Ms: last161,
          },
          memoryMiB: suiteAMem,
        });
      }

      await clearAllCaches();
      resetBenchCounters();
      Object.assign(state, origState);
      state.lastCommittedCamera = null;
      state.lastCommittedFrame = null;
      dirtyCanvasKey = null;
      glDirtyKey = null;
      await renderFrame(false);
      return {
        schema: "starfire.m7.device_self_benchmark.v1",
        generatedAtUtc: new Date().toISOString(),
        device: {
          userAgent: navigator.userAgent,
          hardwareConcurrency: navigator.hardwareConcurrency || null,
          devicePixelRatio: window.devicePixelRatio || 1,
          maxTextureUnits: glInfo.maxTextureUnits,
          maxSamplersUsedPerPass: glInfo.maxSamplersUsedPerPass,
          samplersPerPass: { ...glInfo.samplersPerPass },
          d3d11TextureRedlinePass: glInfo.d3d11TextureRedlinePass,
          webgl2: { ...glInfo },
        },
        selectedCases: selCases,
        results,
      };
    }

    return {
      CFG,
      IDX,
      E7_PACK_IDX,
      glInfo,
      state,
      telemetry,
      worldToRole2Frame,
      resolveL3ToL4Seq,
      isShelterAllowedAt,
      isWetActive,
      isW4ActiveForCam,
      isRole2ActiveForCam,
      isL4W5Active,
      l4W5StateKey,
      getCutCamera,
      setEcosystem,
      setOceanFrame,
      setWorldFrame,
      setL4Frame,
      setSequenceIndex,
      setCamera,
      setCut,
      setL4LodTier,
      setL4BronzeEnabled,
      setL4W5Enabled,
      setL4W5EnableB,
      setL4W5Maint,
      setL4E8Preset,
      setL4E8State,
      setRenderer,
      setScheduleMode,
      setWeatherPreset,
      setDryTimeMin,
      setM1SyncedMask,
      setW4Preset,
      setW4Enabled,
      setW4Age,
      setW4Maint,
      setRole2Enabled,
      setTier,
      setSample,
      setLayers: async (patch) => { Object.assign(state.layers, patch); dirtyCanvasKey = null; glDirtyKey = null; await renderFrame(false); },
      setPureMode: (on) => { state.pureMode = !!on; document.body.classList.toggle("pure-mode", state.pureMode); },
      setInjectedDecodeDelay: (cam, frame, delayMs) => {
        injectedDelayRule = delayMs > 0 ? { cam, frame: Number(frame), delayMs: Number(delayMs) } : null;
      },
      startPlay,
      stopPlay,
      replayFromStart,
      releaseShelterCache,
      releaseL4Cache,
      releaseOceanCache,
      releaseLandCache,
      releaseEcosystemCache,
      clearAllCaches,
      runSelfBenchmark,
      getActiveCanvasPixels,
      getActiveCanvasDataURL,
      getState: () => ({
        ecosystem: state.ecosystem,
        cutId: state.cutId,
        manualCamera: state.manualCamera,
        camera: state.ecosystem === "ocean" ? "Cam_G1_OceanHarbor" : state.camera,
        landCamera: state.camera,
        scheduleMode: state.scheduleMode,
        rendererPolicy: state.rendererPolicy,
        renderer: state.renderer,
        e7PackEnabled: state.e7PackEnabled,
        batchReadEnabled: state.batchReadEnabled,
        imgDecEnabled: state.imgDecEnabled,
        buildState: state.buildState,
        gateAllowed: state.gateAllowed,
        gateVerdict: state.gateVerdict,
        gateReason: state.gateReason,
        worldFrame: state.worldFrame,
        l4Frame: state.l4Frame,
        l3ToL4SeqIdx: state.l3ToL4SeqIdx,
        oceanFrame: state.oceanFrame,
        role2Frame: worldToRole2Frame(state.worldFrame),
        shelterAllowed: isShelterAllowedAt(state.worldFrame),
        lastCommittedCamera: state.lastCommittedCamera,
        lastCommittedFrame: state.lastCommittedFrame,
        playing: state.playing,
        shipmentCount: state.shipmentCount,
        shipmentArmed: state.shipmentArmed,
        warehouseStoredCount: state.warehouseStoredCount,
        warehouseStoredArmed: state.warehouseStoredArmed,
        oceanPodDockedCount: state.oceanPodDockedCount,
        oceanPodDockedArmed: state.oceanPodDockedArmed,
        lastL4Id43OccludedPx: state.lastL4Id43OccludedPx,
        lastG1CoralArch52OccludedPx: state.lastG1CoralArch52OccludedPx,
        simDispatch: state.simDispatch,
        l4LodTier: state.l4LodTier,
        l4BronzeEnabled: state.l4BronzeEnabled,
        l4W5Enabled: state.l4W5Enabled,
        l4W5EnableB: state.l4W5EnableB,
        l4W5Dust: state.l4W5Dust,
        l4W5Damp: state.l4W5Damp,
        l4W5Age: state.l4W5Age,
        l4W5Maint: state.l4W5Maint,
        l4W5Preset: state.l4W5Preset,
        weatherPreset: state.weatherPreset,
        wetEnabled: state.wetEnabled,
        rainWetness: state.rainWetness,
        dryTimeMin: state.dryTimeMin,
        m1SyncedMask: state.m1SyncedMask,
        w4Enabled: state.w4Enabled,
        w4Preset: state.w4Preset,
        w4Age: state.w4Age,
        w4Maint: state.w4Maint,
        role2Enabled: state.role2Enabled,
        coldLoadMs: state.coldLoadMs,
        lastRenderMs: state.lastRenderMs,
        lastSwitchMs: state.lastSwitchMs,
        ready: state.ready,
        glInfo: { ...glInfo, samplersPerPass: { ...glInfo.samplersPerPass } },
        telemetry: {
          ...telemetry,
          lastPhaseMs: { ...telemetry.lastPhaseMs },
          packFetchLogCount: telemetry.packFetchLog.length,
          e7PackFetchLogCount: telemetry.e7PackFetchLog.length,
        },
      }),
      boot: async () => {
        const tBoot = performance.now();
        if (state.ecosystem === "ocean") {
          evaluateOceanDockEvent(state.oceanFrame, false);
        } else {
          evaluateShipmentEvent(state.worldFrame, false);
          evaluateWarehouseStoreEvent(state.l4Frame, false);
        }
        await renderFrame(false);
        state.coldLoadMs = Number((performance.now() - tBoot).toFixed(2));
        state.ready = true;
        if (onHudUpdate) onHudUpdate();
      },
    };
  };
})();
