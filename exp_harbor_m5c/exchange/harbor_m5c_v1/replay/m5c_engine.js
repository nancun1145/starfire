/*
 * Starfire M5c — Living Harbor Unified 3-Camera Playback Engine
 * (M5 B_tail_work + W3b Surface Wetness + W4 Bridge Facade Weathering + E7 Second Profession + <=16-Sampler WebGL2)
 *
 * Unifies:
 *   - M5 Editorial Cut Schedules: B_tail_work (default: f060-095 Lookback -> f096-161 Work),
 *     Cut_B2 (f060-095 Lookback -> f096-143 Work -> f144-161 Shelter), Cut_A (legacy M3),
 *     plus manual f111-161 Cam_M4_Shelter selection (disabled & zero-residual outside [111,161]).
 *   - M3c/M5b Mode D+ Scheduling: native async createImageBitmap shallow lookahead (la=2),
 *     in-flight pack coalescing, 8 retained *_static_shared terminal slices (0 duplicate packs),
 *     strict {cam, frame, epoch} cancellation & stale discard, Mode C baseline, & 404 loose-PNG fallback.
 *   - W2b/W3/W3b Surface Wetness + W4 Stone Bridge Facade Multi-Timescale Weathering:
 *     Shared dry_time_min (0..90 min) clock decoupled from world frame f, orthogonal W4 age [0..1] &
 *     maintenance [0..1] (never reset on cut/scrub/pause), strict 0 LSB when OFF/T0/S4, strict 0 px
 *     W4∩W3b and unwritable leak, on-demand mask loading (w4Bytes = 0 B when OFF/T0).
 *   - E7 Second Profession (Dockyard Apron Carpenter): 60f piecewise-mapped to f060-161 aligned at
 *     f111->8, f136->25, f161->54 (0 px 2D overlap with E6 Porter across all 102 frames),
 *     true 4-actor depth sorting (crate=0, worker=1, role2=1.5, ship=2), pixel-wise max(porter_T3, role2_T3)
 *     ground shadow union (zero double-darkening), on-demand loading (role2Bytes = 0 B when OFF),
 *     and safe auto-hide in Cam_M4_Shelter with zero errors & zero residual pixels.
 *   - Windows D3D11 Safe Multi-Pass WebGL2 (MAX_TEXTURE_IMAGE_UNITS <= 16 Hard Redline):
 *     Pass 0 (packMasksProg): 3 samplers -> packs static deck/shadow/water masks into 1 RGBA8 texture.
 *     Pass 1 (staticWeatherProg): 6 samplers -> renders plate + W4 + W3b into cached FBO (only on state change).
 *     Pass 2 (dynCompProg): 14 samplers (<= 16!) -> dirty-rect gl.SCISSOR_TEST 4-actor depth + max() shadow
 *     composite + explicit inside-rect 1x1 gl.readPixels completion fence.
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

  // ===========================================================================
  // WINDOWS D3D11 SAFE MULTI-PASS WEBGL2 SHADERS (STRICTLY <= 16 SAMPLERS/PASS!)
  //   Pass 0 (packMasksProg):     3 samplers  (uDeckMask, uShadowMask, uWaterMask)
  //   Pass 1 (staticWeatherProg): 6 samplers  (uPlate, uWetStone, uWetWood, uW4Bridge, uW4Waterline, uW4Writable)
  //   Pass 2 (dynCompProg):      14 samplers  (uBasePlate, uStaticRg16, uStaticMasks, uDeckAlpha, uRole2Shadow,
  //                                            uWaterRgba, uShipRgba/16, uWorkerRgba/16, uCrateRgba/16, uRole2Rgba/16)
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

  window.createM5cEngine = function createM5cEngine(opts) {
    const IDX = window.__M3B_INDEX__ || window.__M3B_ASSET_INDEX__;
    const PACK_IDX = window.__M3B_PACK_C_INDEX__ || null;
    const CFG = window.__M5C_CONFIG__;
    const GATE = window.STARFIRE_E2_STATE_GATE || null;
    if (!IDX || !CFG) throw new Error("Missing __M3B_INDEX__ or __M5C_CONFIG__");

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
    };

    const budgetMiB = Math.max(32, Math.min(256, Number(params.get("budgetMiB") || 76)));
    const lookaheadFrames = Math.max(1, Math.min(4, Number(params.get("la") || 2)));
    const prefetchEnabledParam = params.get("prefetch") !== "0";
    const forceNoGl = params.get("noWebGL") === "1";

    const F_MIN = CFG.worldFrameMin;
    const F_MAX = CFG.worldFrameMax;
    const SH_MIN = CFG.shelterFrameRange[0];
    const SH_MAX = CFG.shelterFrameRange[1];
    const LANDING_F = CFG.landingFrame;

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

    // WebGL2 compositor context + GPU hardware/software capability + strict <=16 sampler audit
    const gl = forceNoGl ? null : canvasGl.getContext("webgl2", {
      antialias: false, alpha: false, depth: false, stencil: false,
      premultipliedAlpha: false, preserveDrawingBuffer: true,
    });
    let glVao = null, dummyTex = null, scratchFbo = null;
    let packProg = null, packLocs = {};
    let staticProg = null, staticLocs = {};
    let dynProg = null, dynLocs = {};
    const fencePx = new Uint8Array(4);

    const glInfo = {
      available: false,
      unmaskedVendor: "N/A",
      unmaskedRenderer: "N/A",
      isSoftwareRenderer: true,
      maxTextureUnits: 0,
      samplersPerPass: { pass0_packMasks: 0, pass1_staticWeather: 0, pass2_dynamicComposite: 0 },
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

        const s0 = countActiveSamplers(gl, packProg);
        const s1 = countActiveSamplers(gl, staticProg);
        const s2 = countActiveSamplers(gl, dynProg);
        glInfo.samplersPerPass = { pass0_packMasks: s0, pass1_staticWeather: s1, pass2_dynamicComposite: s2 };
        glInfo.maxSamplersUsedPerPass = Math.max(s0, s1, s2);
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
        packProg = staticProg = dynProg = null;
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

    const state = {
      cutId: reqCut,
      manualCamera: initManualCam,
      camera: initCam,
      scheduleMode: initScheduleMode,
      rendererPolicy: reqRend === "auto" ? "auto" : initRenderer,
      renderer: initRenderer,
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
      // Unified W3b + W4 decoupled multi-timescale clocks (never reset on cut/pause/scrub!)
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
      layers: { bg: true, wetness: true, w4: true, shadow: true, water: true, ship: true, worker: true, crate: true, role2: true },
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
      blockedMeta.textContent = `sample=${state.buildState} | verdict=${state.gateVerdict} | simDispatch=0 | zero_built_flash=true | prefetch=0`;
    }

    // =========================================================================
    // HONEST TELEMETRY (CPU + Staging + PackBuf + GPU VRAM + W3b + W4 + Role2 + Shelter)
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
    };

    const seenPackIds = new Set();
    const packFetchCounts = new Map();

    // Caches
    const staticCpuCache = new Map();
    const dynCpuCache = new Map();
    const wetnessCpuCache = new Map();
    const w4CpuCache = new Map();        // cam -> { roi, rgbaFull, wlFull, bytes }
    const staticGpuCache = new Map();    // cam -> { cfg, plate, statRg16, staticMasksTex?, shipRgba?, shipRg16?, compKey, compTex, compBytes, bytes }
    const dynGpuCache = new Map();
    const wetnessGpuCache = new Map();
    const w4GpuCache = new Map();        // cam -> { roi, halfRes, bridgeTex, wlTex, writableTex?, bytes }

    const packBufferCache = new Map();
    const inFlightPacks = new Map();
    const failedPacks = new Set();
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

    function isWetActive() {
      return !!(state.wetEnabled && state.layers.wetness && state.rainWetness > 1e-6 && state.dryTimeMin < 90.0);
    }
    function isW4ActiveForCam(cam) {
      if (cam === "Cam_M4_Shelter" || !CFG.w4Facade.cameras[cam]) return false;
      if (!state.w4Enabled || !state.layers.w4) return false;
      const rainOn = state.rainWetness > 1e-6 && state.dryTimeMin < 90.0;
      const ageOn = state.w4Age > 1e-6;
      return rainOn || ageOn;
    }
    function isRole2ActiveForCam(cam) {
      return !!(state.role2Enabled && state.layers.role2 && cam !== "Cam_M4_Shelter");
    }
    function isShelterAllowedAt(f) {
      return f >= SH_MIN && f <= SH_MAX;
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
      let cSt = 0, cDyn = 0, cWet = 0, cW4 = 0, shCpu = 0;
      for (const [cam, v] of staticCpuCache.entries()) {
        const b = v.bytes + (v.compBytes || 0);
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
      for (const v of w4CpuCache.values()) cW4 += v.bytes;

      let staging = 0;
      for (const v of asyncBitmapCache.values()) {
        if (!v.cancelled) staging += v.bytes;
      }
      let pBuf = 0;
      for (const v of packBufferCache.values()) pBuf += v.bytes;
      for (const v of sharedEndPoseSlices.values()) pBuf += v.byteLength;

      let gSt = 0, gDyn = 0, gWet = 0, gW4 = 0, shGpu = 0;
      for (const [cam, v] of staticGpuCache.entries()) {
        const b = v.bytes + (v.compBytes || 0);
        gSt += b;
        if (cam === "Cam_M4_Shelter") shGpu += b;
      }
      for (const v of dynGpuCache.values()) {
        gDyn += v.bytes;
        if (v.cam === "Cam_M4_Shelter") shGpu += v.bytes;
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
    }

    // =========================================================================
    // BITMAP PIXEL EXTRACTION (Canvas2D) & GPU TEXTURE UPLOAD (WebGL2)
    // =========================================================================
    function extractPixelsFromBitmap(bm, needStraightAlpha) {
      const w = bm.width, h = bm.height;
      if (needStraightAlpha && readerGl) {
        readerGl.pixelStorei(readerGl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, false);
        readerGl.pixelStorei(readerGl.UNPACK_COLORSPACE_CONVERSION_WEBGL, readerGl.NONE);
        readerGl.bindTexture(readerGl.TEXTURE_2D, readerTex);
        readerGl.texParameteri(readerGl.TEXTURE_2D, readerGl.TEXTURE_MIN_FILTER, readerGl.NEAREST);
        readerGl.texParameteri(readerGl.TEXTURE_2D, readerGl.TEXTURE_MAG_FILTER, readerGl.NEAREST);
        readerGl.texImage2D(readerGl.TEXTURE_2D, 0, readerGl.RGBA, readerGl.RGBA, readerGl.UNSIGNED_BYTE, bm);
        readerGl.bindFramebuffer(readerGl.FRAMEBUFFER, readerFbo);
        readerGl.framebufferTexture2D(readerGl.FRAMEBUFFER, readerGl.COLOR_ATTACHMENT0, readerGl.TEXTURE_2D, readerTex, 0);
        const out = new Uint8ClampedArray(w * h * 4);
        readerGl.readPixels(0, 0, w, h, readerGl.RGBA, readerGl.UNSIGNED_BYTE, out);
        readerGl.bindFramebuffer(readerGl.FRAMEBUFFER, null);
        return { w, h, data: out };
      }
      if (c2dScratch.width !== w || c2dScratch.height !== h) { c2dScratch.width = w; c2dScratch.height = h; }
      c2dScratchCtx.clearRect(0, 0, w, h);
      c2dScratchCtx.drawImage(bm, 0, 0);
      return { w, h, data: c2dScratchCtx.getImageData(0, 0, w, h).data };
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
    // M3PK PACK PARSER, COALESCING & DIRECT FETCH (ON-DEMAND W3b/W4/ROLE2/SHELTER)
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

    function evictPackBuffersIfNeeded(keepPackId) {
      while (packBufferCache.size > MAX_PACK_BUFFERS) {
        let oldestK = null, oldestSeq = Infinity;
        for (const [k, v] of packBufferCache.entries()) {
          if (k === keepPackId) continue;
          if (v.lastUsedSeq < oldestSeq) { oldestSeq = v.lastUsedSeq; oldestK = k; }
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
          } else if (category === "w4") {
            telemetry.w4NetworkRequests += 1;
            telemetry.w4NetworkBytes += buf.byteLength;
          } else if (category === "role2") {
            telemetry.role2NetworkRequests += 1;
            telemetry.role2NetworkBytes += buf.byteLength;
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
      const relMap = PACK_IDX ? (PACK_IDX.rel_to_pack || PACK_IDX.relToPack) : null;
      const packId = relMap ? relMap[rel] : null;
      if (packId && !failedPacks.has(packId)) {
        try {
          const pk = await fetchPack(packId, isPrefetch, frameStats);
          const span = pk.entries.get(rel);
          if (span) return { blob: new Blob([pk.u8.subarray(span[0], span[0] + span[1])], { type: "image/png" }), bytes: span[1] };
        } catch (_) {
          telemetry.packFallbackCount += 1;
        }
      }
      return fetchDirectUrlBlob(bases.m3RuntimeBase + rel, "m3_loose", isPrefetch);
    }

    // =========================================================================
    // ASYNC IMAGEBITMAP LOOKAHEAD & EPOCH CANCELLATION
    // =========================================================================
    function startBitmapLookahead(assetSpec, needStraightAlpha, cam, frame, epoch) {
      const bk = assetSpec.key;
      if (asyncBitmapCache.has(bk)) return;
      const ent = { promise: null, bm: null, bytes: 0, cam, frame, epoch, cancelled: false };
      ent.promise = (async () => {
        try {
          const res = assetSpec.kind === "m3"
            ? await fetchM3AssetBlob(assetSpec.rel, true, null)
            : await fetchDirectUrlBlob(assetSpec.url, assetSpec.category, true);
          if (ent.cancelled || epoch < validStreamEpoch) return null;
          const bm = await createImageBitmap(res.blob, {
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
          asyncBitmapCache.delete(k);
        }
      }
      updateMemoryTelemetry();
    }

    async function acquireBitmap(assetSpec, needStraightAlpha, isPrefetch, frameStats) {
      const bk = assetSpec.key;
      if (asyncBitmapCache.has(bk)) {
        const ent = asyncBitmapCache.get(bk);
        asyncBitmapCache.delete(bk);
        const bm = ent.bm || await ent.promise;
        ent.bm = null;
        if (bm && !ent.cancelled) {
          if (frameStats) frameStats.lookaheadHit = true;
          updateMemoryTelemetry();
          return bm;
        }
      }
      const res = assetSpec.kind === "m3"
        ? await fetchM3AssetBlob(assetSpec.rel, isPrefetch, frameStats)
        : await fetchDirectUrlBlob(assetSpec.url, assetSpec.category, isPrefetch);
      return await createImageBitmap(res.blob, {
        premultiplyAlpha: needStraightAlpha ? "none" : "default",
        colorSpaceConversion: "none",
      });
    }

    // =========================================================================
    // ASSET SPEC RESOLVERS (M3 / M4b / W3b / W4 / E7 Role 2)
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
      const b = bases.e7Role2Base + dir + "/";
      const mk = (sub) => ({ kind: "direct", key: `e7:${dir}/${sub}`, url: b + sub, category: "role2" });
      return {
        r2Frame: r2f,
        roi,
        rgba: mk(`rgba/f${pad3(r2f)}.png`),
        rg16: mk(`rg16_id/f${pad3(r2f)}.png`),
        shadow: mk(`deck_t3_alpha/f${pad3(r2f)}.png`),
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
        const bm = await acquireBitmap(spec, !spec.isL8, isPrefetch, frameStats);
        const o = extractPixelsFromBitmap(bm, !spec.isL8);
        bm.close();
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
        const [brBm, wlBm, wrBm] = await Promise.all([
          acquireBitmap(specs.bridge, true, isPrefetch, frameStats),
          acquireBitmap(specs.waterline, false, isPrefetch, frameStats),
          specs.writable ? acquireBitmap(specs.writable, false, isPrefetch, frameStats) : Promise.resolve(null),
        ]);
        const brO = extractPixelsFromBitmap(brBm, true);
        const wlO = extractPixelsFromBitmap(wlBm, false);
        const wrO = wrBm ? extractPixelsFromBitmap(wrBm, false) : null;
        brBm.close(); wlBm.close(); if (wrBm) wrBm.close();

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
          asyncBitmapCache.delete(k);
        }
      }
      telemetry.shelterReclaimedBytesTotal += reclaimed;
      updateMemoryTelemetry();
      if (onHudUpdate) onHudUpdate();
      return reclaimed;
    }

    // =========================================================================
    // SHALLOW LOOKAHEAD SCHEDULER (Zero-Download Shelter / W4 / Role2 Guards!)
    // =========================================================================
    function scheduleShallowLookahead(curCam, curF, epoch, isSequential) {
      if (state.scheduleMode === "C" || !prefetchEnabledParam || !state.gateAllowed) return;
      const L = state.layers;
      const dir = state.lastDirection >= 0 ? 1 : -1;
      const minF = dir > 0 ? curF : (curF - lookaheadFrames);
      const maxF = dir > 0 ? (curF + lookaheadFrames) : curF;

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
        if (targetCam === "Cam_M4_Shelter" && !isShelterAllowedAt(tf)) continue;
        const isGl = state.renderer === "webgl2";
        const hasKey = (k) => isGl ? dynGpuCache.has("gpu:" + k) : dynCpuCache.has(k);

        if (targetCam === "Cam_M4_Shelter") {
          const sp = getShelterFrameSpecs(tf);
          if (L.water && L.ship && !hasKey(sp.water.key)) startBitmapLookahead(sp.water, true, targetCam, tf, epoch);
          if (L.shadow && !hasKey(sp.deck.key)) startBitmapLookahead(sp.deck, true, targetCam, tf, epoch);
          if (L.worker) {
            if (isGl) {
              if (!hasKey(sp.workerRgba.key)) startBitmapLookahead(sp.workerRgba, true, targetCam, tf, epoch);
              if (!hasKey(sp.workerRg16.key)) startBitmapLookahead(sp.workerRg16, false, targetCam, tf, epoch);
            } else if (!dynCpuCache.has(sp.workerRgba.key + "|" + sp.workerRg16.key)) {
              startBitmapLookahead(sp.workerRgba, true, targetCam, tf, epoch);
              startBitmapLookahead(sp.workerRg16, false, targetCam, tf, epoch);
            }
          }
          if (L.crate) {
            if (isGl) {
              if (!hasKey(sp.crateRgba.key)) startBitmapLookahead(sp.crateRgba, true, targetCam, tf, epoch);
              if (!hasKey(sp.crateRg16.key)) startBitmapLookahead(sp.crateRg16, false, targetCam, tf, epoch);
            } else if (!dynCpuCache.has(sp.crateRgba.key + "|" + sp.crateRg16.key)) {
              startBitmapLookahead(sp.crateRgba, true, targetCam, tf, epoch);
              startBitmapLookahead(sp.crateRg16, false, targetCam, tf, epoch);
            }
          }
          continue;
        }
        const refs = getM3FrameRefs(targetCam, tf);
        const mk = (rel) => ({ kind: "m3", key: "m3:" + rel, rel });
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
        // Only prefetch E7 Role 2 when explicitly enabled!
        if (isRole2ActiveForCam(targetCam)) {
          const r2s = getRole2FrameSpecs(targetCam, tf);
          if (L.shadow && !hasKey(r2s.shadow.key)) startBitmapLookahead(r2s.shadow, false, targetCam, tf, epoch);
          if (isGl) {
            if (!hasKey(r2s.rgba.key)) startBitmapLookahead(r2s.rgba, true, targetCam, tf, epoch);
            if (!hasKey(r2s.rg16.key)) startBitmapLookahead(r2s.rg16, false, targetCam, tf, epoch);
          } else if (!dynCpuCache.has(r2s.rgba.key + "|" + r2s.rg16.key)) {
            startBitmapLookahead(r2s.rgba, true, targetCam, tf, epoch);
            startBitmapLookahead(r2s.rg16, false, targetCam, tf, epoch);
          }
        }
      }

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
    function compositeCanvas2D(cam, camLayerKey, st, plateU8, plateLin, rois, L, deckObj, r2ShdObj, waterObj, actList, useDirtyRect) {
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
        if (!r || r[2] <= 0 || r[3] <= 0) return;
        if (r[0] < cx0) cx0 = r[0];
        if (r[1] < cy0) cy0 = r[1];
        if (r[0] + r[2] > cx1) cx1 = r[0] + r[2];
        if (r[1] + r[3] > cy1) cy1 = r[1] + r[3];
      };

      if (cam === "Cam_M4_Shelter") {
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
        // Layer 1: T3 deck shadow with pixel-wise max(porter_T3, role2_T3) union!
        if (L.shadow && (deckObj || r2ShdObj)) {
          const [dx0, dy0, drw, drh] = rois.deck;
          expandDirty(rois.deck);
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
              const gi = gyRow + x;
              if (!dAllow[gi]) continue;
              const si = dRow + x;
              const a1 = dData ? dData[si] : 0;
              const a2 = r2Data ? r2Data[si] : 0;
              const rawA = a1 >= a2 ? a1 : a2;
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
        // Layer 2: Dynamic water V2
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

      // Layer 3: 4-Actor True Depth Sorting (zero-allocation 4-slot network + per-row active span skip)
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
          // Find active actors intersecting scanline gy (avoids scanning empty gaps when Role 2 is far right!)
          let rowMinX = IMG_W, rowMaxX = 0;
          for (let k = 0; k < nAct; k++) {
            const r = actList[k].roi;
            if (gy >= r[1] && gy < r[1] + r[3]) {
              if (r[0] < rowMinX) rowMinX = r[0];
              if (r[0] + r[2] > rowMaxX) rowMaxX = r[0] + r[2];
            }
          }
          if (rowMaxX <= rowMinX) continue;
          const xStart = Math.max(ux0, rowMinX), xEnd = Math.min(ux1, rowMaxX);
          const gRow = gy * IMG_W;
          for (let gx = xStart; gx < xEnd; gx++) {
            const gi = gRow + gx;
            const szTol = statZ[gi] + ZTOL;
            let cnt = 0;
            let k0 = 0, a0 = 0, r0 = 0, g0 = 0, b0 = 0;
            let k1 = 0, a1 = 0, r1 = 0, g1 = 0, b1 = 0;
            let k2 = 0, a2 = 0, r2 = 0, g2 = 0, b2 = 0;
            let k3 = 0, a3 = 0, r3 = 0, g3 = 0, b3 = 0;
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
    // WEBGL2 PASS 2 DRAW + EXPLICIT COMPLETION FENCE (14 SAMPLERS <= 16!)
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

      const glCamLayerKey = `${cam}|${staticCompositeKey(cam)}|${L.bg?1:0}${L.wetness?1:0}${L.w4?1:0}${L.shadow?1:0}${L.water?1:0}${L.ship?1:0}${L.worker?1:0}${L.crate?1:0}${state.role2Enabled&&L.role2?1:0}`;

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

      let pDeck = Promise.resolve(null), pR2Shd = Promise.resolve(null), pWater = Promise.resolve(null);
      let pShip = Promise.resolve(null), pWorker = Promise.resolve(null), pCrate = Promise.resolve(null), pRole2 = Promise.resolve(null);
      let rois;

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

      const [deckObj, r2ShdObj, waterObj, shipObj, workerObj, crateObj, role2Obj] = await Promise.all([
        pDeck, pR2Shd, pWater, pShip, pWorker, pCrate, pRole2,
      ]);
      if (injectedDelayRule && injectedDelayRule.cam === targetCam && injectedDelayRule.frame === targetFrame && injectedDelayRule.delayMs > 0) {
        await new Promise((r) => setTimeout(r, injectedDelayRule.delayMs));
      }
      if (myRenderEpoch !== navEpoch || targetCam !== state.camera || targetFrame !== state.worldFrame) {
        telemetry.staleDiscardedCount += 1;
        return false;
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

      const camLayerKey = `${targetCam}|${compKey}|${L.bg?1:0}${L.wetness?1:0}${L.w4?1:0}${L.shadow?1:0}${L.water?1:0}${L.ship?1:0}${L.worker?1:0}${L.crate?1:0}${r2On?1:0}`;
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
    // INTERACTIVE CONTROLS & REAL-TIME LOOP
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
      staticCpuCache.clear(); dynCpuCache.clear(); wetnessCpuCache.clear(); w4CpuCache.clear();
      packBufferCache.clear(); sharedEndPoseSlices.clear(); failedPacks.clear();
      if (gl) {
        for (const v of staticGpuCache.values()) {
          gl.deleteTexture(v.plate.tex); gl.deleteTexture(v.statRg16.tex);
          if (v.staticMasks) gl.deleteTexture(v.staticMasks.tex);
          if (v.shipRgba) gl.deleteTexture(v.shipRgba.tex);
          if (v.shipRg16) gl.deleteTexture(v.shipRg16.tex);
          if (v.compTex) gl.deleteTexture(v.compTex.tex);
        }
        for (const v of dynGpuCache.values()) gl.deleteTexture(v.tex);
        for (const v of wetnessGpuCache.values()) gl.deleteTexture(v.tex);
        for (const v of w4GpuCache.values()) {
          gl.deleteTexture(v.bridge.tex); gl.deleteTexture(v.waterline.tex);
          if (v.writable) gl.deleteTexture(v.writable.tex);
        }
      }
      staticGpuCache.clear(); dynGpuCache.clear(); wetnessGpuCache.clear(); w4GpuCache.clear();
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

    async function setCamera(cam, manual) {
      const t0 = performance.now();
      if (cam === "Cam_M4_Shelter" && !isShelterAllowedAt(state.worldFrame)) {
        telemetry.shelterBlockedOutOfRangeCount += 1;
        state.camera = getCutCamera(state.cutId, state.worldFrame);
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
      await renderFrame(false);
      state.lastSwitchMs = Number((performance.now() - t0).toFixed(2));
      if (onHudUpdate) onHudUpdate();
      return true;
    }

    async function setCut(cutId) {
      if (!CFG.cuts[cutId]) return false;
      const prevCam = state.camera;
      state.cutId = cutId;
      state.manualCamera = false;
      state.camera = getCutCamera(cutId, state.worldFrame);
      if (prevCam === "Cam_M4_Shelter" && state.camera !== "Cam_M4_Shelter") releaseShelterCache();
      await renderFrame(false);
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
      if (state.worldFrame >= F_MAX) {
        state.worldFrame = F_MIN;
        state.shipmentCount = 0;
        state.shipmentArmed = true;
      }
      const slotMs = 1000 / CFG.fps;
      const startWall = performance.now() - (state.worldFrame - F_MIN) * slotMs;
      const step = async () => {
        if (!state.playing) return;
        const curF = state.worldFrame;
        const cam = state.manualCamera ? state.camera : getCutCamera(state.cutId, curF);
        const cut = state.camera !== cam;
        state.camera = cam;
        await setWorldFrame(curF, { streamContinue: !cut && curF > F_MIN });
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
    // UPGRADED REAL-DEVICE HARDWARE GPU ONE-CLICK BENCHMARK (L0 & L3 SELECTABLE!)
    // Explicitly outputs maxTextureUnits, samplersPerPass, maxSamplersUsedPerPass
    // =========================================================================
    async function runSelfBenchmark(onProgress, benchOpts) {
      stopPlay();
      const selTiers = (benchOpts && Array.isArray(benchOpts.tiers) && benchOpts.tiers.length)
        ? benchOpts.tiers.filter((t) => !!CFG.tiers[t])
        : ["L0", "L3"];
      const pctOf = (arr, q) => {
        if (!arr.length) return 0;
        const s = arr.slice().sort((a, b) => a - b);
        return Number(s[Math.min(s.length - 1, Math.floor(s.length * q))].toFixed(2));
      };
      const origState = {
        cutId: state.cutId, manualCamera: state.manualCamera, camera: state.camera,
        renderer: state.renderer, scheduleMode: state.scheduleMode,
        weatherPreset: state.weatherPreset, wetEnabled: state.wetEnabled,
        rainWetness: state.rainWetness, dryTimeMin: state.dryTimeMin,
        w4Enabled: state.w4Enabled, w4Preset: state.w4Preset, w4Age: state.w4Age, w4Maint: state.w4Maint,
        role2Enabled: state.role2Enabled, worldFrame: state.worldFrame,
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
      for (const r of renderers) for (const tierId of selTiers) cases.push({ renderer: r, tier: tierId });

      const results = [];
      for (let idx = 0; idx < cases.length; idx++) {
        const c = cases[idx];
        if (onProgress) onProgress(`运行 ${idx + 1}/${cases.length}: ${c.renderer} · ${c.tier}...`);
        await clearAllCaches();
        resetPeakWatermarks();
        state.cutId = "B_tail_work"; state.manualCamera = false;
        state.scheduleMode = "D+"; state.renderer = c.renderer;
        applyTierSilent(c.tier);
        resetTimelineStart();

        // Suite A: forced 102f
        const commits = [], decs = [], comps = [], ups = [], p1s = [], draws = [], fences = [];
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
            ups.push(ph.glUploadMs); p1s.push(ph.glPass1Ms); draws.push(ph.glDrawSubmitMs); fences.push(ph.glFenceMs);
          }
        }
        const wallA = Number((performance.now() - t0A).toFixed(2));
        const suiteAMem = {
          cpuSimPeak: Number((telemetry.simultaneousCpuMemoryBytesPeak / 1048576).toFixed(2)),
          gpuTexPeak: Number((telemetry.gpuTextureBytesPeak / 1048576).toFixed(2)),
          totalSimPeak: Number((telemetry.simultaneousTotalMemoryBytesPeak / 1048576).toFixed(2)),
        };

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
          tier: c.tier,
          tierSpec: CFG.tiers[c.tier],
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
      resetPeakWatermarks();
      Object.assign(state, origState);
      state.lastCommittedCamera = null;
      state.lastCommittedFrame = null;
      dirtyCanvasKey = null;
      glDirtyKey = null;
      await renderFrame(false);
      return {
        schema: "starfire.m5c.device_self_benchmark.v1",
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
        cut: "B_tail_work",
        selectedTiers: selTiers,
        results,
      };
    }

    return {
      CFG,
      IDX,
      glInfo,
      state,
      telemetry,
      worldToRole2Frame,
      isShelterAllowedAt,
      isWetActive,
      isW4ActiveForCam,
      isRole2ActiveForCam,
      getCutCamera,
      setWorldFrame,
      setCamera,
      setCut,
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
        role2Frame: worldToRole2Frame(state.worldFrame),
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
