/**
 * Starfire Civilization — M4 v2 Hardened Procedural Spatial Soundscape Engine
 * Zero external audio | Autoplay-safe live AudioContext & OfflineAudioContext
 * Hardening: C2 tanh soft-limiter, auto-suspend on mute, full transient cleanup, unified weather aliases
 * Exposes: window.StarfireSoundscape (alias: window.TechLabAudio)
 */
(function (global) {
'use strict';

const SPEED_OF_SOUND = 343.0, LAYER_XFADE = 0.8, WEATHER_XFADE = 1.0;
const CLIP_KNEE = 0.72, CLIP_CEIL = 0.94, CLIP_HEAD = 4.0, SUSPEND_MS = 75;
const LAYERS = ['L1', 'L2', 'L3'];
const WEATHERS = ['clear', 'drizzle', 'thunderstorm', 'blizzard', 'autumn'];
const WEATHER_ALIASES = {};
for (const g of [
  ['clear', 'sunny', 'fair', 'spring', 'summer'],
  ['drizzle', 'rain', 'rainy', 'shower'],
  ['thunderstorm', 'storm', 'stormy', 'tempest'],
  ['blizzard', 'snow', 'snowy', 'winter'],
  ['autumn', 'fall', 'windy', 'breeze']
]) for (const k of g) WEATHER_ALIASES[k] = g[0];
const TONE_DB = { clear: 2, drizzle: -1, thunderstorm: -4.5, blizzard: -2.5, autumn: 0.5 };
const clamp = (v, lo, hi) => (v < lo ? lo : v > hi ? hi : v);
let CLIP_CURVE = null;

/** Normalize canonical or alias weather names safely without throwing */
function normalizeWeather(w) { return typeof w === 'string' ? (WEATHER_ALIASES[w.trim().toLowerCase()] || 'clear') : 'clear'; }

/** Wire AudioNodes sequentially; returns head node */
function wire(...n) { for (let i = 0; i < n.length - 1; i++) n[i].connect(n[i + 1]); return n[0]; }

/** C2-smooth soft-knee tanh limiter curve (linear <= 0.72, asymptotic ceiling 0.94, exact 0->0) */
function getSoftClipCurve() {
  if (CLIP_CURVE) return CLIP_CURVE;
  const n = 8193, mid = (n - 1) / 2, k = CLIP_CEIL - CLIP_KNEE, c = new Float32Array(n);
  for (let i = 0; i < n; i++) {
    const u = ((i - mid) / mid) * CLIP_HEAD, a = Math.abs(u);
    c[i] = a <= CLIP_KNEE ? u : Math.sign(u) * (CLIP_KNEE + k * Math.tanh((a - CLIP_KNEE) / k));
  }
  return (CLIP_CURVE = c);
}

/** Deterministic Mulberry32 PRNG */
function makeRng(seed) {
  let s = (seed >>> 0) || 0x5f3759df;
  return () => {
    s = (s + 0x6d2b79f5) >>> 0;
    let t = Math.imul(s ^ (s >>> 15), 1 | s);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

/** Seamless looping stereo white / pink (Paul Kellet) / brown noise buffers */
function makeNoiseBuffers(ctx, rng, sec) {
  const sr = ctx.sampleRate, len = Math.max(4096, Math.floor(sr * sec)), xf = Math.min(Math.floor(sr * 0.08), len >> 3);
  const out = { white: ctx.createBuffer(2, len, sr), pink: ctx.createBuffer(2, len, sr), brown: ctx.createBuffer(2, len, sr) };
  for (let ch = 0; ch < 2; ch++) {
    const wD = out.white.getChannelData(ch), pD = out.pink.getChannelData(ch), bD = out.brown.getChannelData(ch);
    let b0 = 0, b1 = 0, b2 = 0, b3 = 0, b4 = 0, b5 = 0, b6 = 0, br = 0, pM = 1e-5, bM = 1e-5;
    for (let i = 0; i < len; i++) {
      const w = rng() * 2 - 1; wD[i] = w * 0.85;
      b0 = 0.99886 * b0 + w * 0.0555179; b1 = 0.99332 * b1 + w * 0.0750759;
      b2 = 0.969 * b2 + w * 0.153852; b3 = 0.8665 * b3 + w * 0.3104856;
      b4 = 0.55 * b4 + w * 0.5329522; b5 = -0.7616 * b5 - w * 0.016898;
      pD[i] = b0 + b1 + b2 + b3 + b4 + b5 + b6 + w * 0.5362; b6 = w * 0.115926;
      pM = Math.max(pM, Math.abs(pD[i]));
      br = (br + 0.032 * w) * 0.992; bD[i] = br; bM = Math.max(bM, Math.abs(br));
    }
    for (let i = 0; i < len; i++) { pD[i] *= 0.85 / pM; bD[i] *= 0.85 / bM; }
    for (const d of [wD, pD, bD]) for (let i = 0; i < xf; i++) { const a = i / xf; d[i] = d[i] * a + d[len - xf + i] * (1 - a); }
  }
  return out;
}

/** Stereo mountain canyon reverb impulse response */
function makeCanyonIR(ctx, rng, dur) {
  const sr = ctx.sampleRate, len = Math.floor(sr * dur), ir = ctx.createBuffer(2, len, sr);
  const taps = [[0.036, 0.42, 0.16], [0.071, 0.18, 0.38], [0.124, 0.31, 0.14], [0.188, 0.15, 0.27], [0.265, 0.2, 0.12], [0.36, 0.11, 0.17]];
  for (let ch = 0; ch < 2; ch++) {
    const d = ir.getChannelData(ch);
    for (let i = 0, lp = 0; i < len; i++) {
      const t = i / sr;
      lp += (0.24 - 0.18 * Math.min(1, t / dur)) * ((rng() * 2 - 1) - lp);
      d[i] = lp * Math.exp(-t * 2.55) * (1 - Math.exp(-t * 45)) * 0.38;
    }
    for (const [sec, gL, gR] of taps) {
      const idx = Math.floor(sec * sr), g = ch ? gR : gL;
      if (idx + 8 < len) for (let j = 0; j < 8; j++) d[idx + j] += g * Math.exp(-j * 0.45) * 0.28;
    }
  }
  return ir;
}

class StarfireSoundscape {
  constructor(opts = {}) {
    this._ext = opts.ctx || null; this.ctx = null;
    this.isOffline = Boolean(this._ext && typeof OfflineAudioContext !== 'undefined' && this._ext instanceof OfflineAudioContext);
    this._owns = !this._ext; this._rng = makeRng(opts.seed ?? 20260417);
    this._auto = opts.autoEvents ?? true; this._amb = opts.ambientEnabled ?? true;
    this._layer = LAYERS.includes(opts.layer) ? opts.layer : 'L1';
    this._weather = normalizeWeather(opts.weather);
    this._vol = clamp(opts.masterVolume ?? 0.78, 0, 1);
    this._muted = opts.muted !== undefined ? Boolean(opts.muted) : !this.isOffline;
    this._unlocked = this.isOffline; this._dead = this._built = false;
    this._pers = []; this._tSet = new Set(); this._trans = 0;
    this._lg = {}; this._wg = {}; this._n = {};
    this._buf = this._tmr = this._suspTmr = this._fb = this._wb = null;
    this._nxt = { a: 0, b: 0, c: 0 };
    this._m = { lastThunderDelay: null, lastThunderDistance: null, thunderCount: 0, hornCount: 0, chimeCount: 0, anvilCount: 0, birdCount: 0, creakCount: 0, cleanedNodes: 0 };
    if (this._ext) { this.ctx = this._ext; this._init(); }
  }

  /* ---------------- Public Lifecycle & Control API ---------------- */

  async unlock() {
    if (this._dead) return { unlocked: false, muted: true, state: 'closed' };
    this._cancelSusp();
    if (!this.ctx) {
      const AC = global.AudioContext || global.webkitAudioContext;
      if (!AC) throw new Error('Web Audio API unavailable');
      this.ctx = new AC(); this._owns = true;
    }
    if (!this._built) this._init();
    if (!this.isOffline && this.ctx.state === 'suspended') { try { await this.ctx.resume(); } catch (_) {} }
    this._unlocked = this.isOffline || this.ctx.state === 'running';
    this._applyMaster(false); this._ensureSched();
    return { unlocked: this._unlocked, muted: this._muted, state: this.ctx.state };
  }

  async toggleMute() { return this.setMuted(!this._muted); }

  async setMuted(muted) {
    if (this._dead) return { muted: true, unlocked: false, state: this.ctx?.state || 'closed' };
    this._muted = Boolean(muted);
    if (!this._muted) {
      this._cancelSusp();
      if (!this.isOffline && (!this._unlocked || !this._built || !this.ctx || this.ctx.state === 'suspended')) await this.unlock();
      else if (this._built) this._applyMaster(false);
    } else {
      if (this._built) this._applyMaster(false);
      if (!this.isOffline && this.ctx && this._built) {
        this._cancelSusp();
        this._suspTmr = setTimeout(() => {
          this._suspTmr = null;
          if (!this._dead && this._muted && this.ctx?.state === 'running' && this.ctx.suspend) {
            try { this.ctx.suspend().catch(() => {}); } catch (_) {}
          }
        }, SUSPEND_MS);
      }
    }
    return { muted: this._muted, unlocked: this._unlocked, state: this.ctx?.state || 'uninitialized' };
  }

  setMasterVolume(vol) { this._vol = clamp(Number(vol) || 0, 0, 1); if (this._built) this._applyMaster(false); return this._vol; }

  setLayer(layer, imm) {
    if (!LAYERS.includes(layer)) throw new Error('Invalid layer: ' + layer);
    this._layer = layer; if (this._built) this._applyLayers(Boolean(imm)); return layer;
  }

  setWeather(weather, imm) {
    const nw = normalizeWeather(weather);
    this._weather = nw; if (this._built) this._applyWeather(Boolean(imm)); return nw;
  }

  triggerLightning(distanceMeters, pan, atTime) {
    const dist = distanceMeters !== undefined ? clamp(Number(distanceMeters), 275, 860) : 275 + this._rng() * 585;
    const sp = pan !== undefined ? clamp(Number(pan), -0.8, 0.8) : this._rng() * 1.5 - 0.75;
    const delaySec = dist / SPEED_OF_SOUND, flashTime = atTime !== undefined ? Number(atTime) : (this.ctx?.currentTime || 0);
    this._m.lastThunderDelay = delaySec; this._m.lastThunderDistance = dist; this._m.thunderCount++;
    if (this._canPlay()) this._synthThunder(flashTime, delaySec, dist, sp);
    return { delaySec, distanceMeters: dist, pan: sp, flashTime };
  }

  playRaidHorn(atTime) {
    const startTime = atTime !== undefined ? Number(atTime) : (this.ctx ? this.ctx.currentTime + 0.01 : 0);
    this._m.hornCount++; if (this._canPlay()) this._synthHorn(startTime);
    return { durationSec: 3.1, fundamentalHz: 92.5, startTime };
  }

  playWonderChime(atTime) {
    const startTime = atTime !== undefined ? Number(atTime) : (this.ctx ? this.ctx.currentTime + 0.01 : 0);
    this._m.chimeCount++; if (this._canPlay()) this._synthChime(startTime);
    return { durationSec: 4.6, chord: 'Dmaj9', startTime };
  }

  getAnalyserData(freqOut, waveOut) {
    const an = this._n.an, binCount = an ? an.frequencyBinCount : 1024;
    const freq = freqOut || (this._fb?.length === binCount ? this._fb : (this._fb = new Uint8Array(binCount)));
    const wave = waveOut || (this._wb?.length === binCount ? this._wb : (this._wb = new Uint8Array(binCount)));
    if (!an || this._muted || !this._unlocked || this._dead || (!this.isOffline && this.ctx?.state !== 'running')) {
      freq.fill(0); wave.fill(wave instanceof Float32Array ? 0 : 128);
      return { freq, wave, binCount, sampleRate: this.ctx?.sampleRate || 44100, rms: 0, peak: 0 };
    }
    freq instanceof Float32Array ? an.getFloatFrequencyData(freq) : an.getByteFrequencyData(freq);
    wave instanceof Float32Array ? an.getFloatTimeDomainData(wave) : an.getByteTimeDomainData(wave);
    let sq = 0, peak = 0; const f32 = wave instanceof Float32Array;
    for (let i = 0; i < wave.length; i++) { const s = Math.abs(f32 ? wave[i] : (wave[i] - 128) / 128); sq += s * s; if (s > peak) peak = s; }
    return { freq, wave, binCount, sampleRate: this.ctx.sampleRate, rms: Math.sqrt(sq / wave.length), peak };
  }

  getState() {
    return {
      layer: this._layer, weather: this._weather, muted: this._muted, unlocked: this._unlocked,
      masterVolume: this._vol, isOffline: this.isOffline, contextState: this.ctx?.state || 'uninitialized',
      sampleRate: this.ctx?.sampleRate || 0, activeVoices: this._voices(),
      lastThunderDelay: this._m.lastThunderDelay, destroyed: this._dead
    };
  }

  getMetrics() {
    const p = this._built && this._amb ? this._pers.length : 0;
    return {
      activeVoices: p + this._trans, persistentVoices: p, transientVoices: this._trans,
      layer: this._layer, weather: this._weather, muted: this._muted, unlocked: this._unlocked,
      masterVolume: this._vol, sampleRate: this.ctx?.sampleRate || 0, ...this._m
    };
  }

  destroy() {
    if (this._dead) return;
    this._dead = true; this._cancelSusp();
    if (this._tmr !== null) { clearInterval(this._tmr); this._tmr = null; }
    for (const s of this._pers) { try { s.stop(); s.disconnect(); } catch (_) {} }
    this._pers = [];
    for (const e of this._tSet) { e.done = true; try { e.src.stop(); } catch (_) {} this._end(e.nodes); }
    this._tSet.clear(); this._trans = 0;
    for (const n of Object.values(this._n)) { try { n?.disconnect(); } catch (_) {} }
    if (this.ctx && this._owns && !this.isOffline && this.ctx.close) { try { this.ctx.close(); } catch (_) {} }
    this._built = this._unlocked = false;
  }

  /* ---------------- DSP Graph, Spatial Layers & Weather Beds ---------------- */

  _cancelSusp() { if (this._suspTmr !== null) { clearTimeout(this._suspTmr); this._suspTmr = null; } }
  _canPlay() { return this._built && !this._dead && (!this._muted || this.isOffline); }
  _end(nodes) { for (const n of nodes) { try { n.disconnect(); } catch (_) {} } this._m.cleanedNodes += nodes.length; }

  _init() {
    if (this._built || !this.ctx) return;
    const ctx = this.ctx;
    this._buf = makeNoiseBuffers(ctx, this._rng, 4.0);
    const lBus = this._g(1), tone = this._f('highshelf', 1900, 0.7, 0);
    const wBus = this._g(1), ev = this._g(1), rev = this._g(1), mix = this._g(1);
    const conv = ctx.createConvolver(); conv.buffer = makeCanyonIR(ctx, this._rng, 2.2);
    const revOut = this._g(0.72), lim = ctx.createDynamicsCompressor();
    lim.threshold.value = -3.5; lim.knee.value = 6; lim.ratio.value = 8; lim.attack.value = 0.002; lim.release.value = 0.11;
    const master = this._g(this._muted ? 0 : this._vol), preClip = this._g(1 / CLIP_HEAD);
    const softClip = ctx.createWaveShaper(); softClip.curve = getSoftClipCurve(); softClip.oversample = '2x';
    const an = ctx.createAnalyser(); an.fftSize = 2048; an.smoothingTimeConstant = 0.8;

    wire(lBus, tone, mix); wBus.connect(mix); ev.connect(mix); wire(rev, conv, revOut, mix);
    wire(mix, lim, master, preClip, softClip, an, ctx.destination);
    this._n = { lBus, tone, wBus, ev, rev, conv, revOut, mix, lim, master, preClip, softClip, an };

    if (this._amb) { this._buildLayers(lBus); this._buildWeathers(wBus); }
    else { LAYERS.forEach(l => (this._lg[l] = this._g(0))); WEATHERS.forEach(w => (this._wg[w] = this._g(0))); }
    this._built = true;
    this._applyLayers(true); this._applyWeather(true); this._applyMaster(true);
    if (this.isOffline && this._auto && this._amb) this._schedOffline(ctx.length / ctx.sampleRate);
    else this._ensureSched();
  }

  _buildLayers(dest) {
    const l1 = this._lg.L1 = wire(this._g(0), dest);
    const lp = this._f('lowpass', 180, 1.3); this._lfo(0.08, 40, lp.frequency);
    wire(lp, this._g(0.16), l1); wire(this._osc('sine', 55), this._g(0.105), l1); wire(this._osc('sine', 82.41), this._g(0.11), lp);
    for (const [f, p, a] of [[109.7, -0.45, 0.1], [110.3, 0.45, 0.1], [164.81, 0, 0.06]]) wire(this._osc('sawtooth', f), this._g(a), this._p(p), lp);
    this._bands(l1, [['pink', 310, 1.8, 0.25, -0.78, 0.13, 120, 0, 0], ['pink', 440, 1.9, 0.24, 0.78, 0.17, 155, 0, 1.7]]);
    const shim = wire(this._g(0.014), l1); this._lfo(0.11, 0.005, shim.gain);
    this._osc('sine', 329.63).connect(shim); this._osc('sine', 493.88).connect(shim);

    this._bands(this._lg.L2 = wire(this._g(0), dest), [
      ['pink', 920, 0.85, 0.56, -0.58, 0.27, 230, 0, 0.4], ['pink', 1850, 1.05, 0.44, 0.58, 0.41, 420, 0, 2.1], ['pink', 420, 1.1, 0.24, 0, 0.18, 90, 0, 1.1]
    ]);
    this._bands(this._lg.L3 = wire(this._g(0), dest), [
      ['pink', 410, 2.3, 0.68, -0.38, 0.45, 165, 0.54, 0.25], ['pink', 960, 2.6, 0.28, 0.42, 0.72, 260, 0.22, 1.85], ['brown', 185, 3.0, 0.52, 0, 0.45, 0, 0.18, 0.9]
    ]);
  }

  _buildWeathers(dest) {
    const specs = {
      clear: [['pink', 560, 0.65, 0.04, 0, 0, 0, 0, 0.3]],
      drizzle: [['white', 2800, 0.8, 0.16, 0, 1.3, 0, 0.03, 0.6, 'highpass'], ['pink', 1750, 1.3, 0.11, 0, 0, 0, 0, 2.4]],
      thunderstorm: [['white', 2100, 0.5, 0.34, 0, 0, 0, 0, 1.2], ['pink', 340, 2, 0.46, 0, 0.22, 150, 0, 2.8, 'lowpass'], ['brown', 95, 1.3, 0.78, 0, 0.16, 0, 0.16, 0.1, 'lowpass']],
      blizzard: [['pink', 920, 10.5, 1.05, -0.68, 0.21, 300, 0, 0.7], ['pink', 1420, 11.5, 0.95, 0.68, 0.29, 380, 0, 2.3], ['white', 3300, 1.4, 0.22, 0, 0.37, 0, 0.07, 1.9, 'highpass'], ['pink', 280, 1.5, 0.24, 0, 0, 0, 0, 3.1]],
      autumn: [['pink', 680, 2.6, 0.26, -0.48, 0.23, 220, 0.06, 0.5], ['white', 3900, 2.1, 0.16, 0.52, 0.78, 700, 0.06, 1.9]]
    };
    for (const w of WEATHERS) this._bands(this._wg[w] = wire(this._g(0), dest), specs[w]);
  }

  _applyLayers(imm) { const t = this.ctx.currentTime, d = imm ? 0 : LAYER_XFADE; LAYERS.forEach(l => this._lg[l] && this._ramp(this._lg[l].gain, l === this._layer ? 1 : 0, t, d)); }
  _applyWeather(imm) {
    const t = this.ctx.currentTime, d = imm ? 0 : WEATHER_XFADE;
    WEATHERS.forEach(w => this._wg[w] && this._ramp(this._wg[w].gain, w === this._weather ? 1 : 0, t, d));
    if (this._n.tone) this._ramp(this._n.tone.gain, TONE_DB[this._weather] ?? 0, t, d);
  }
  _applyMaster(imm) { this._n.master && this._ramp(this._n.master.gain, this._muted ? 0 : this._vol, this.ctx.currentTime, (imm || this.isOffline) ? 0 : 0.06); }

  /* ---------------- Periodic Procedural Micro-Events ---------------- */

  _ensureSched() {
    if (this.isOffline || !this._auto || !this._amb || this._tmr !== null || !this._built || this._dead) return;
    const now = this.ctx.currentTime; this._nxt = { a: now + 1.1, b: now + 0.8, c: now + 1.0 };
    this._tmr = setInterval(() => {
      if (this._dead || this._muted || !this._unlocked || this.ctx.state !== 'running') return;
      const t = this.ctx.currentTime;
      if (this._layer === 'L2') {
        if (t >= this._nxt.a - 0.5) { this._anvil(Math.max(t + 0.05, this._nxt.a), this._rng() * 1.1 - 0.55); this._nxt.a = Math.max(t, this._nxt.a) + 2.4 + this._rng() * 2.6; }
        if (this._weather !== 'blizzard' && t >= this._nxt.b - 0.5) {
          const prob = this._weather === 'thunderstorm' ? 0.25 : this._weather === 'autumn' ? 0.6 : 0.92;
          if (this._rng() < prob) this._bird(Math.max(t + 0.05, this._nxt.b), (this._rng() < 0.5 ? -1 : 1) * (0.45 + this._rng() * 0.4));
          this._nxt.b = Math.max(t, this._nxt.b) + 1.9 + this._rng() * 2.8;
        }
      } else if (this._layer === 'L3' && t >= this._nxt.c - 0.5) {
        this._creak(Math.max(t + 0.05, this._nxt.c), this._rng() * 1.2 - 0.6);
        this._nxt.c = Math.max(t, this._nxt.c) + 2.1 + this._rng() * 2.5;
      }
    }, 450);
  }

  _schedOffline(dur) {
    if (this._layer === 'L2') {
      for (let t = 0.55; t < dur - 0.4; t += 1.45 + this._rng() * 0.5) this._anvil(t, this._rng() * 1.1 - 0.55);
      if (this._weather !== 'blizzard') for (let t = 0.35; t < dur - 0.4; t += 1.25 + this._rng() * 0.6) this._bird(t, (this._rng() < 0.5 ? -1 : 1) * (0.5 + this._rng() * 0.35));
    } else if (this._layer === 'L3') {
      for (let t = 0.45; t < dur - 0.6; t += 1.35 + this._rng() * 0.55) this._creak(t, this._rng() * 1.2 - 0.6);
    }
  }

  _anvil(t, pan) {
    const f0 = 790 + this._rng() * 130, bus = this._g(0.42), p = this._p(clamp(pan || 0, -0.85, 0.85)), rG = this._g(0.62);
    wire(bus, p, this._lg.L2 || this._n.ev); wire(p, rG, this._n.rev);
    [[1, 0.22, 1.15], [1.58, 0.16, 0.85], [2.24, 0.13, 0.6], [2.91, 0.09, 0.42], [3.76, 0.06, 0.28]].forEach(
      ([r, a, d], i) => this._tone('sine', f0 * r, t, 0.003, d, a, bus, 0, i === 0 ? [bus, p, rG] : null)
    );
    this._burst('white', 'bandpass', 3600, 2.2, t, 0.001, 0.022, 0.2, bus, false);
    this._m.anvilCount++;
  }

  _bird(t, pan) {
    const p = this._p(clamp(pan || 0, -0.88, 0.88)), rG = this._g(0.38);
    p.connect(this._lg.L2 || this._n.ev); wire(p, rG, this._n.rev);
    const n = 2 + Math.floor(this._rng() * 3), root = 2700 + this._rng() * 1100;
    for (let i = 0, cur = t; i < n; i++) {
      const dur = 0.075 + this._rng() * 0.055, fA = root * (0.92 + this._rng() * 0.25);
      const car = this.ctx.createOscillator(), mod = this.ctx.createOscillator(), mG = this._g(110), env = this._env(cur, 0.115, dur * 0.22, dur * 0.78);
      this._sweep(car.frequency, fA, fA * (i % 2 ? 0.78 : 1.24), cur, cur + dur);
      mod.frequency.setValueAtTime(38 + this._rng() * 28, cur);
      wire(mod, mG, car.frequency); wire(car, env, p);
      this._track(mod, cur, cur + dur + 0.02, [mG]);
      this._track(car, cur, cur + dur + 0.02, i === n - 1 ? [env, p, rG] : [env]);
      cur += dur + 0.045 + this._rng() * 0.04;
    }
    this._m.birdCount++;
  }

  _creak(t, pan) {
    const dur = 0.65 + this._rng() * 0.55, p = this._p(clamp(pan || 0, -0.75, 0.75)), rG = this._g(0.16);
    p.connect(this._lg.L3 || this._n.ev); wire(p, rG, this._n.rev);
    const exc = this.ctx.createOscillator(); exc.type = 'sawtooth';
    const slip = 21 + this._rng() * 14; this._sweep(exc.frequency, slip, slip * 0.62, t, t + dur);
    const noise = this._src('white', true), nG = this._g(0.25), mix = this._g(1);
    exc.connect(mix); wire(noise, nG, mix);
    const bp = this._f('bandpass', 280, 11), f0 = 240 + this._rng() * 190, env = this._env(t, 0.42, dur * 0.28, dur * 0.4, dur * 0.32);
    this._sweep(bp.frequency, f0, f0 * (this._rng() < 0.5 ? 0.64 : 1.48), t, t + dur);
    wire(mix, bp, env, p);
    this._track(exc, t, t + dur + 0.03, [mix, bp, env, p, rG]); this._track(noise, t, t + dur + 0.03, [nG]);
    this._m.creakCount++;
  }

  /* ---------------- Rolling Thunder & Ceremony Stingers ---------------- */

  _synthThunder(flash, delay, dist, pan) {
    const dn = (dist - 275) / 585, dg = 1 - 0.32 * dn, airLP = 1450 - 780 * dn, hit = flash + delay;
    const fP = wire(this._p(pan), this._n.ev);
    this._burst('white', 'highpass', 4800, 1, flash, 0.003, 0.021, 0.026 * dg, fP, false, [fP]);
    const cP = this._p(pan); cP.connect(this._n.ev); cP.connect(this._n.rev);
    const crack = this._src('white', true), cLP = this._f('lowpass', airLP, 1.1), cE = this._env(hit, 0.72 * dg, 0.006, 0.46);
    this._sweep(cLP.frequency, airLP, 190, hit, hit + 0.48);
    wire(crack, cLP, cE, cP); this._track(crack, hit, hit + 0.56, [cLP, cE, cP]);
    const shock = this.ctx.createOscillator(), sE = this._env(hit, 0.56 * dg, 0.006, 0.24);
    this._sweep(shock.frequency, 92, 34, hit, hit + 0.24);
    wire(shock, sE, cP); this._track(shock, hit, hit + 0.30, [sE]);
    const rE = this.ctx.createGain(), rumble = this._src('brown', true), rLP = this._f('lowpass', 82, 1.4), rP = this._p(pan * 0.2);
    rE.gain.setValueAtTime(0.0001, hit); rE.gain.linearRampToValueAtTime(0.44 * dg, hit + 0.16);
    rE.gain.exponentialRampToValueAtTime(0.10 * dg, hit + 1.25); rE.gain.exponentialRampToValueAtTime(0.0001, hit + 3.3);
    wire(rumble, rLP, rE, rP, this._n.ev); this._track(rumble, hit, hit + 3.35, [rLP, rE, rP]);
    const sgn = pan <= 0 ? 1 : -1;
    for (const [dt, ep, lp, amp, dur] of [[0.42, sgn * 0.76, 520, 0.62, 1.25], [0.96, -sgn * 0.68, 310, 0.38, 1.65], [1.58, sgn * 0.52, 180, 0.25, 2.05]]) {
      const p = this._p(ep), rG = this._g(0.45); p.connect(this._n.ev); wire(p, rG, this._n.rev);
      this._burst('brown', 'lowpass', lp, 1.2, hit + dt, 0.05, dur, amp * dg, p, true, [p, rG]);
    }
  }

  _synthHorn(t) {
    const f0 = 92.5, dur = 2.75, mix = this._g(1), lp = this._f('lowpass', 240, 2.2);
    this._sweep(lp.frequency, 240, 980, t, t + 0.28); lp.frequency.exponentialRampToValueAtTime(520, t + dur);
    const env = this._env(t, 0.52, 0.19, 1.2, 1.36), vib = this.ctx.createOscillator(), vG = this._g(0);
    vib.frequency.setValueAtTime(4.7, t); vG.gain.setValueAtTime(0, t); vG.gain.linearRampToValueAtTime(1.2, t + 0.45); vib.connect(vG);
    for (const [type, m, a] of [['sawtooth', 1, 0.42], ['sawtooth', 1.005, 0.3], ['triangle', 2, 0.22], ['sine', 3, 0.18], ['sine', 5, 0.11]]) {
      const o = this.ctx.createOscillator(), og = this._g(a); o.type = type;
      this._sweep(o.frequency, f0 * m * 0.935, f0 * m, t, t + 0.22);
      o.frequency.setValueAtTime(f0 * m, t + 1.85); o.frequency.exponentialRampToValueAtTime(f0 * m * 0.965, t + dur);
      vG.connect(o.frequency); wire(o, og, mix); this._track(o, t, t + dur + 0.05, [og]);
    }
    this._burst('pink', 'bandpass', 680, 2.5, t, 0.14, 0.51, 0.11, mix, true);
    const bp = this._f('bandpass', 462.5, 3), bpG = this._g(0.55), mP = this._p(-0.22), rG = this._g(0.72);
    const dly = this.ctx.createDelay(1), eLP = this._f('lowpass', 390, 1), eG = this._g(0.34), eP = this._p(0.55);
    dly.delayTime.value = 0.52;
    wire(mix, lp, env, mP, this._n.ev); wire(mix, bp, bpG, env); wire(mP, rG, this._n.rev);
    wire(env, dly, eLP, eG, eP, this._n.ev); eP.connect(this._n.rev);
    this._track(vib, t, t + dur + 0.6, [vG, mix, lp, bp, bpG, env, mP, rG, dly, eLP, eG, eP]);
  }

  _synthChime(t) {
    const mG = this._g(0.85), rG = this._g(0.78); mG.connect(this._n.ev); wire(mG, rG, this._n.rev);
    for (const [bt, f, pan, g, ratios] of [[t, 293.66, -0.25, 0.3, [0.5, 1, 1.5, 2, 2.756, 4.07]], [t + 0.24, 440, 0.32, 0.22, [1, 2, 2.756, 4.07]]]) {
      const bp = wire(this._p(pan), mG);
      ratios.forEach((r, i) => this._tone('sine', f * r, bt, 0.006, Math.max(0.75, 3.3 / Math.pow(r + 0.3, 0.72)), g / (1 + i * 0.55), bp, 0, i === 0 ? [bp] : null));
      this._burst('white', 'bandpass', 3200, 2.4, bt, 0.001, 0.017, 0.11, bp, false);
    }
    const lp = wire(this._f('lowpass', 480, 1.1), mG);
    this._sweep(lp.frequency, 480, 1950, t, t + 1.15); lp.frequency.exponentialRampToValueAtTime(860, t + 4.3);
    const ch = [[146.83, -0.15, 0.14], [220, 0.18, 0.11], [293.66, -0.45, 0.1], [369.99, 0.45, 0.1], [554.37, -0.65, 0.08], [659.25, 0.65, 0.08]];
    ch.forEach(([f, pan, a], i) => {
      const p = wire(this._p(pan), lp);
      this._tone('triangle', f * 0.997, t, 0.7, 2.55, a * 0.55, p, 1.15);
      this._tone('triangle', f * 1.003, t, 0.7, 2.55, a * 0.55, p, 1.15, i === 5 ? [p, lp] : [p]);
    });
    [[880, -0.55, 0.055], [1174.66, 0.55, 0.048], [1318.51, 0, 0.038]].forEach(([f, pan, a], i) => {
      const sp = wire(this._p(pan), mG);
      this._tone('sine', f, t + 0.25, 0.9, 3.35, a, sp, 0, i === 2 ? [sp, mG, rG] : [sp]);
    });
  }

  /* ---------------- Compact DSP Node Helpers ---------------- */

  _g(v) { const g = this.ctx.createGain(); g.gain.value = v; return g; }
  _p(v) { const p = this.ctx.createStereoPanner(); p.pan.value = clamp(v || 0, -1, 1); return p; }
  _f(t, f, q, db) { const n = this.ctx.createBiquadFilter(); n.type = t; n.frequency.value = f; if (q !== undefined) n.Q.value = q; if (db !== undefined) n.gain.value = db; return n; }
  _osc(t, f) { const o = this.ctx.createOscillator(); o.type = t; o.frequency.value = f; o.start(0); this._pers.push(o); return o; }
  _src(k, loop) { const s = this.ctx.createBufferSource(); s.buffer = this._buf[k]; s.loop = Boolean(loop); return s; }
  _lfo(hz, d, param) { wire(this._osc('sine', hz), this._g(d), param); }
  _sweep(p, v0, v1, t0, t1) { p.setValueAtTime(v0, t0); p.exponentialRampToValueAtTime(v1, t1); }
  _bands(dest, rows) {
    for (const [k, fc, q, gv, pan, lfo, fm, gm, off, ft] of rows) {
      const s = this._src(k, true); s.start(0, (off || 0) % this._buf[k].duration); this._pers.push(s);
      const f = this._f(ft || 'bandpass', fc, q || 1), g = this._g(gv);
      if (lfo && fm) this._lfo(lfo, fm, f.frequency);
      if (lfo && gm) this._lfo(lfo, gm, g.gain);
      pan ? wire(s, f, g, this._p(pan), dest) : wire(s, f, g, dest);
    }
  }
  _tone(type, f, t, att, rel, amp, dest, hold, extra) {
    const o = this.ctx.createOscillator(), e = this._env(t, amp, att, rel, hold);
    o.type = type; o.frequency.setValueAtTime(f, t); wire(o, e, dest);
    this._track(o, t, t + att + (hold || 0) + rel + 0.04, extra ? [e, ...extra] : [e]);
  }
  _burst(k, ft, fc, q, t, att, rel, amp, dest, loop, extra) {
    const s = this._src(k, loop), f = this._f(ft, fc, q), e = this._env(t, amp, att, rel);
    wire(s, f, e, dest); this._track(s, t, t + att + rel + 0.04, extra ? [f, e, ...extra] : [f, e]);
  }
  _env(t, peak, att, rel, hold) {
    const g = this.ctx.createGain(), pk = Math.max(0.0002, peak), rs = t + att + (hold || 0);
    g.gain.setValueAtTime(0.0001, t); g.gain.linearRampToValueAtTime(pk, t + att);
    if (hold) g.gain.setValueAtTime(pk, rs);
    g.gain.exponentialRampToValueAtTime(0.0001, rs + rel); return g;
  }
  _ramp(p, target, now, dur) {
    if (p.cancelScheduledValues) p.cancelScheduledValues(now);
    if (dur <= 0) p.setValueAtTime(target, now); else { p.setValueAtTime(p.value, now); p.linearRampToValueAtTime(target, now + dur); }
  }
  _track(src, t0, t1, extra) {
    const nodes = extra ? [src, ...extra] : [src], entry = { src, nodes, done: false };
    this._tSet.add(entry); this._trans++;
    src.onended = () => {
      if (entry.done) return;
      entry.done = true; this._tSet.delete(entry); this._trans = Math.max(0, this._trans - 1);
      this._end(nodes);
    };
    src.start(t0); src.stop(t1);
  }
  _voices() { return (!this._built || this._dead || (this._muted && !this.isOffline) || (!this.isOffline && this.ctx?.state !== 'running')) ? 0 : (this._amb ? this._pers.length : 0) + this._trans; }
}

StarfireSoundscape.VERSION = '2.0.0';
StarfireSoundscape.SPEED_OF_SOUND = SPEED_OF_SOUND;
StarfireSoundscape.LAYERS = LAYERS.slice();
StarfireSoundscape.WEATHERS = WEATHERS.slice();
StarfireSoundscape.WEATHER_ALIASES = Object.assign({}, WEATHER_ALIASES);
StarfireSoundscape.normalizeWeather = normalizeWeather;
StarfireSoundscape.create = (opts) => new StarfireSoundscape(opts);
global.StarfireSoundscape = StarfireSoundscape;
global.TechLabAudio = StarfireSoundscape;
if (typeof module !== 'undefined' && module.exports) module.exports = StarfireSoundscape;
})(typeof window !== 'undefined' ? window : globalThis);
