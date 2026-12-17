#!/usr/bin/env python3
"""
Starfire 05 · A1 Step 1: 100% Deterministic Python DSP Physical Modeling &
Offline Procedural Composition of Adaptive Multi-Biome Audio Stems.

Copyright / Provenance:
  100% original procedural synthesis in Python (NumPy + SciPy), zero third-party
  samples or network downloads. Project-original MIT / CC BY 4.0 license.

Outputs:
  - 48 kHz / 16-bit Stereo PCM WAV masters (`assets/wav_masters/`)
  - Web-compressed Ogg Opus (`libopus`, exact 0-sample delta at 48 kHz) (`assets/web_ogg/`)
    - 8 Seamless Prime-Length / Phase-Locked Looping Stems (4 Music + 4 Ambience)
    - 8 Activity Event One-Shots
    - 2 Deliberate Negative Counterexamples (CE-A1-1_HardCutClick, CE-A1-2_ClippingAndLoopDrift)
  - Synthesis manifest (`data/a1_step1_synthesis_manifest.json`)
"""

import argparse
import json
import math
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from scipy import signal

from dsp_metrics import (
    SR_DEFAULT,
    integrated_lufs,
    sample_peak_dbfs,
    sha256_file,
    soft_ceiling_limiter,
    true_peak_dbtp,
    write_wav_stereo_pcm16,
)

SR = SR_DEFAULT

# Musical pitch table (Hz, A4 = 440 Hz)
NOTE_HZ = {
    "C2": 65.406, "D2": 73.416, "E2": 82.407, "F2": 87.307, "G2": 97.999, "A2": 110.000, "B2": 123.471,
    "C3": 130.813, "D3": 146.832, "E3": 164.814, "F3": 174.614, "G3": 195.998, "A3": 220.000, "B3": 246.942,
    "C4": 261.626, "D4": 293.665, "E4": 329.628, "F4": 349.228, "G4": 391.995, "A4": 440.000, "B4": 493.883,
    "C5": 523.251, "D5": 587.330, "E5": 659.255, "G5": 783.991, "A5": 880.000,
}


# ---------------------------------------------------------------------------
# Core Seamless Looping, Reverb & Spatialization Helpers
# ---------------------------------------------------------------------------

def stereo_pan(mono: np.ndarray, pan: float = 0.0) -> np.ndarray:
    """Equal-power pan in [-1.0 (left), +1.0 (right)]."""
    ang = (np.clip(pan, -1.0, 1.0) + 1.0) * (math.pi * 0.25)
    return np.column_stack([mono * math.cos(ang), mono * math.sin(ang)])


def add_event(buf: np.ndarray, sig_stereo: np.ndarray, t_sec: float, sr: int = SR):
    i0 = int(round(t_sec * sr))
    n = sig_stereo.shape[0]
    i1 = min(i0 + n, buf.shape[0])
    if i0 < buf.shape[0] and i1 > i0:
        buf[i0:i1] += sig_stereo[: i1 - i0]


def fold_seamless_loop(ext_stereo: np.ndarray, loop_samples: int) -> np.ndarray:
    """
    Circular tail folding: wraps all reverb / resonance tails past `loop_samples`
    seamlessly back onto the beginning of the loop. Guarantees continuous phase,
    exact constant energy, and zero click across t = T -> 0!
    """
    out = np.zeros((loop_samples, 2), dtype=np.float64)
    n_ext = ext_stereo.shape[0]
    pos = 0
    while pos < n_ext:
        chunk = min(loop_samples, n_ext - pos)
        out[:chunk] += ext_stereo[pos : pos + chunk]
        pos += chunk
    return out


def make_periodic_noise_band(
    duration_sec: float,
    sr: int,
    f_lo: float,
    f_hi: float,
    slope_exp: float,
    rng: np.random.Generator,
) -> np.ndarray:
    """
    Exact circularly periodic colored noise synthesized directly in the RFFT domain.
    Mathematically C-infinity periodic modulo N = int(duration_sec * sr)!
    """
    n = int(round(duration_sec * sr))
    freqs = np.fft.rfftfreq(n, d=1.0 / sr)
    mag = np.zeros_like(freqs)
    band = (freqs >= max(f_lo, 1.0 / duration_sec)) & (freqs <= f_hi)
    # Smooth cosine roll-in and roll-out skirts to prevent sharp spectral ringing
    mag[band] = (freqs[band] / max(f_lo, 1.0)) ** (-slope_exp)
    # Taper edges smoothly
    if np.any(band):
        f_b = freqs[band]
        lo_t = np.clip((f_b - f_lo) / max(0.25 * f_lo, 8.0), 0.0, 1.0)
        hi_t = np.clip((f_hi - f_b) / max(0.25 * f_hi, 40.0), 0.0, 1.0)
        mag[band] *= np.sin(0.5 * math.pi * lo_t) * np.sin(0.5 * math.pi * hi_t)
    phases = rng.uniform(0.0, 2.0 * math.pi, size=freqs.shape)
    spec = mag * np.exp(1j * phases)
    spec[0] = 0.0
    if n % 2 == 0:
        spec[-1] = np.real(spec[-1])
    x = np.fft.irfft(spec, n=n)
    x /= max(float(np.std(x)), 1e-9)
    return x


def apply_stereo_hall_reverb(
    stereo: np.ndarray,
    sr: int,
    rt60: float = 2.0,
    wet: float = 0.28,
    lp_hz: float = 4200.0,
    rng_seed: int = 101,
) -> np.ndarray:
    """
    Rich natural stereo convolution reverb using a physically modeled early-reflection +
    diffused exponentially decaying stereo impulse response (warm hall / chamber / cathedral).
    """
    rng = np.random.default_rng(rng_seed)
    ir_len = int(round(min(rt60 * 1.15, 4.2) * sr))
    t = np.arange(ir_len, dtype=np.float64) / sr
    decay = np.exp(-6.907755 * t / max(rt60, 0.2))

    # Smooth attack into dense diffuse tail
    env_diff = np.minimum(t / 0.035, 1.0) * decay
    ir_l = rng.standard_normal(ir_len) * env_diff
    ir_r = rng.standard_normal(ir_len) * env_diff

    # Add authentic asymmetric acoustic early reflections
    early_taps = [
        (0.013, 0.55, 0.32), (0.021, 0.36, 0.52), (0.031, 0.44, 0.28),
        (0.043, 0.25, 0.41), (0.058, 0.31, 0.24), (0.074, 0.18, 0.27),
    ]
    for dt, gl, gr in early_taps:
        idx = int(round(dt * sr))
        if idx < ir_len:
            ir_l[idx] += gl * 2.4
            ir_r[idx] += gr * 2.4

    # Frequency-dependent air absorption low-pass on reverb tail
    sos_lp = signal.butter(2, min(lp_hz, sr * 0.42), btype="lowpass", fs=sr, output="sos")
    sos_hp = signal.butter(2, 55.0, btype="highpass", fs=sr, output="sos")
    ir_l = signal.sosfilt(sos_hp, signal.sosfilt(sos_lp, ir_l))
    ir_r = signal.sosfilt(sos_hp, signal.sosfilt(sos_lp, ir_r))

    # Normalize IR energy cleanly
    e_norm = math.sqrt(float(np.sum(ir_l ** 2) + np.sum(ir_r ** 2)) * 0.5) + 1e-12
    ir_l /= e_norm
    ir_r /= e_norm

    wl = signal.fftconvolve(stereo[:, 0], ir_l, mode="full")[: stereo.shape[0]]
    wr = signal.fftconvolve(stereo[:, 1], ir_r, mode="full")[: stereo.shape[0]]
    # Subtle cross-bleed for natural room envelopment
    wet_l = 0.82 * wl + 0.18 * wr
    wet_r = 0.82 * wr + 0.18 * wl
    return (1.0 - wet) * stereo + wet * np.column_stack([wet_l, wet_r])


def remove_dc(stereo: np.ndarray, sr: int = SR) -> np.ndarray:
    """Gentle linear-phase / FFT DC removal preserving exact periodic wrap."""
    return stereo - np.mean(stereo, axis=0, keepdims=True)


# ---------------------------------------------------------------------------
# Physical-Modeling Style E Musical Instruments (Organic, Zero Chiptune!)
# ---------------------------------------------------------------------------

def synth_silk_plucked_string(
    freq: float,
    dur: float,
    vel: float,
    rng: np.random.Generator,
    brightness: float = 0.62,
    pan: float = 0.0,
) -> np.ndarray:
    """
    Karplus-Strong physical model of an ancient silk/gut plucked string (guqin/lyre)
    with warm low-pass pluck excitation, wooden bridge damping, and body resonance.
    """
    n = int(round(dur * SR))
    period = SR / freq
    p_int = max(int(round(period)), 4)

    # Warm finger-plucked initial displacement (low-passed noise burst)
    exc = rng.standard_normal(p_int)
    sos_exc = signal.butter(2, min(freq * (3.2 + 4.0 * brightness), 6500.0), btype="lowpass", fs=SR, output="sos")
    exc = signal.sosfilt(sos_exc, exc)
    # Soft pluck position comb (plucked at ~1/4 string length -> suppresses harsh 4th harmonic)
    exc = exc - 0.35 * np.roll(exc, max(1, p_int // 4))
    exc /= max(float(np.max(np.abs(exc))), 1e-9)

    y = np.zeros(n, dtype=np.float64)
    y[:p_int] = exc

    # String damping factor tuned for natural warm decay
    decay = 0.9958 - 0.0018 * (1.0 - brightness)
    a = 0.52 + 0.24 * brightness
    b = 1.0 - a
    prev = exc[-1]
    for i in range(p_int, n):
        cur = y[i - p_int]
        val = decay * (a * cur + b * prev)
        y[i] = val
        prev = cur

    # Wooden soundboard warmth: subtle body peak around 230 Hz & smooth tail fade
    t = np.arange(n, dtype=np.float64) / SR
    att = np.minimum(t / 0.004, 1.0)
    rel = np.clip((dur - t) / 0.12, 0.0, 1.0) ** 1.5
    y = y * att * rel

    # Soft high-frequency rolloff for silk/gut organic character
    sos_w = signal.butter(2, 4200.0, btype="lowpass", fs=SR, output="sos")
    y = signal.sosfilt(sos_w, y)
    y /= max(float(np.max(np.abs(y))), 1e-9)
    return stereo_pan(y * vel, pan)


def synth_bamboo_woodwind(
    freq: float,
    dur: float,
    vel: float,
    rng: np.random.Generator,
    pan: float = 0.0,
) -> np.ndarray:
    """Warm ancient bamboo/wooden flute sustain with natural breath onset & expressive vibrato."""
    n = int(round(dur * SR))
    t = np.arange(n, dtype=np.float64) / SR

    # Organic vibrato ramping smoothly after 0.35 s
    vib_env = np.clip((t - 0.35) / 0.65, 0.0, 1.0)
    vib = 1.0 + 0.0032 * vib_env * np.sin(2.0 * math.pi * 4.5 * t)
    phase = 2.0 * math.pi * np.cumsum(freq * vib) / SR

    # Warm hollow woodwind harmonic balance (strong fundamental + soft 2nd/3rd/4th)
    sig = (
        1.00 * np.sin(phase)
        + 0.34 * np.sin(2.0 * phase + 0.3)
        + 0.19 * np.sin(3.0 * phase + 0.8)
        + 0.06 * np.sin(4.0 * phase + 1.1)
        + 0.025 * np.sin(5.0 * phase)
    )

    # Soft air-column breath noise centered near 1.5x fundamental
    breath = rng.standard_normal(n)
    f_br = np.clip(freq * 1.6, 250.0, 2600.0)
    sos_br = signal.butter(2, [max(140.0, f_br * 0.65), min(4200.0, f_br * 1.65)], btype="bandpass", fs=SR, output="sos")
    breath = signal.sosfilt(sos_br, breath)
    breath /= max(float(np.std(breath)), 1e-9)

    # Smooth breathy ADSR envelope
    att = np.sin(0.5 * math.pi * np.clip(t / 0.28, 0.0, 1.0))
    rel = np.sin(0.5 * math.pi * np.clip((dur - t) / 0.45, 0.0, 1.0))
    env = att * rel
    out = (sig + 0.045 * breath) * env
    out /= max(float(np.max(np.abs(out))), 1e-9)
    return stereo_pan(out * vel, pan)


def synth_bronze_bianzhong_bell(
    freq: float,
    dur: float,
    vel: float,
    rng: np.random.Generator,
    pan: float = 0.0,
) -> np.ndarray:
    """
    Cast-bronze ceremonial bianzhong / chime modal resonator bank with authentic
    inharmonic metallic bell overtones and soft wooden mallet strike.
    """
    n = int(round(dur * SR))
    t = np.arange(n, dtype=np.float64) / SR
    # Real cast-bronze bell partial ratios (hum, prime, minor-3rd/tierce, quint, nominal, superquint)
    partials = [
        (0.50, 0.30, 1.25),
        (1.00, 1.00, 1.00),
        (1.50, 0.34, 0.85),
        (2.00, 0.46, 0.72),
        (2.41, 0.24, 0.52),
        (2.99, 0.16, 0.40),
        (4.18, 0.09, 0.24),
    ]
    sig = np.zeros(n, dtype=np.float64)
    for ratio, amp, tau_mul in partials:
        f_p = freq * ratio
        if f_p > 9500.0:
            continue
        tau = dur * 0.36 * tau_mul
        # Subtle warm beating pair on prime/hum partials (authentic asymmetric cast bronze!)
        det = 1.0 + rng.uniform(-0.0014, 0.0014)
        ph = rng.uniform(0.0, 2.0 * math.pi)
        p_sig = 0.6 * np.sin(2.0 * math.pi * f_p * t + ph) + 0.4 * np.sin(2.0 * math.pi * f_p * det * t + ph + 0.7)
        sig += amp * p_sig * np.exp(-t / max(tau, 0.05))

    # Soft leather-wrapped wooden mallet strike impulse
    mallet = rng.standard_normal(int(0.035 * SR)) * np.exp(-np.arange(int(0.035 * SR)) / (0.005 * SR))
    sos_m = signal.butter(2, min(freq * 4.0, 2400.0), btype="lowpass", fs=SR, output="sos")
    mallet = signal.sosfilt(sos_m, mallet)
    mallet /= max(float(np.max(np.abs(mallet))), 1e-9)
    sig[: len(mallet)] += 0.24 * mallet

    att = np.clip(t / 0.003, 0.0, 1.0)
    rel = np.clip((dur - t) / 0.25, 0.0, 1.0) ** 1.5
    sig = sig * att * rel
    sig /= max(float(np.max(np.abs(sig))), 1e-9)
    return stereo_pan(sig * vel, pan)


def synth_bowed_cello_section(
    freq: float,
    dur: float,
    vel: float,
    rng: np.random.Generator,
    pan: float = 0.0,
) -> np.ndarray:
    """Warm 3-voice bowed low-string / cello ensemble with wooden body formant filtering."""
    n = int(round(dur * SR))
    t = np.arange(n, dtype=np.float64) / SR
    out = np.zeros((n, 2), dtype=np.float64)

    voices = [(-0.0035, pan - 0.22, 4.7), (0.0, pan, 4.3), (+0.0038, pan + 0.22, 5.1)]
    for det, vpan, vrate in voices:
        vib_env = np.clip((t - 0.30) / 0.70, 0.0, 1.0)
        f_inst = freq * (1.0 + det) * (1.0 + 0.0028 * vib_env * np.sin(2.0 * math.pi * vrate * t + rng.uniform(0, 6.28)))
        ph = 2.0 * math.pi * np.cumsum(f_inst) / SR
        v = np.zeros(n, dtype=np.float64)
        for h in range(1, 13):
            if freq * h > 3600.0:
                break
            v += (1.0 / (h ** 1.38)) * np.sin(h * ph + rng.uniform(0, 0.4))
        # Subtle bow rosin friction texture
        rosin = signal.sosfilt(
            signal.butter(2, [450.0, 2200.0], btype="bandpass", fs=SR, output="sos"),
            rng.standard_normal(n),
        )
        v += 0.018 * (rosin / max(float(np.std(rosin)), 1e-9))
        out += stereo_pan(v, vpan)

    # Cello wooden body warmth: gentle LP @ 1900 Hz + chest resonance emphasis
    sos_lp = signal.butter(2, 1950.0, btype="lowpass", fs=SR, output="sos")
    out = signal.sosfilt(sos_lp, out, axis=0)
    att = np.sin(0.5 * math.pi * np.clip(t / 0.42, 0.0, 1.0))
    rel = np.sin(0.5 * math.pi * np.clip((dur - t) / 0.65, 0.0, 1.0))
    out *= (att * rel)[:, None]
    out /= max(float(np.max(np.abs(out))), 1e-9)
    return out * vel


def synth_frame_drum(freq_base: float, dur: float, vel: float, rng: np.random.Generator, pan: float = 0.0) -> np.ndarray:
    """Restrained deep leather frame drum / war-taiko gravity beat (zero synthetic boom)."""
    n = int(round(dur * SR))
    t = np.arange(n, dtype=np.float64) / SR
    f_t = freq_base * (1.0 + 0.58 * np.exp(-t / 0.022))
    ph = 2.0 * math.pi * np.cumsum(f_t) / SR
    skin = (np.sin(ph) + 0.25 * np.sin(1.59 * ph) * np.exp(-t / 0.09)) * np.exp(-t / 0.16)
    slap = signal.sosfilt(
        signal.butter(2, [120.0, 1200.0], btype="bandpass", fs=SR, output="sos"),
        rng.standard_normal(n) * np.exp(-t / 0.014),
    )
    sig = (skin + 0.22 * slap) * np.clip(t / 0.0025, 0.0, 1.0)
    sig /= max(float(np.max(np.abs(sig))), 1e-9)
    return stereo_pan(sig * vel, pan)


def synth_underwater_glass_pad(
    freq: float,
    dur: float,
    vel: float,
    rng: np.random.Generator,
    pan: float = 0.0,
) -> np.ndarray:
    """Ethereal deep-sea harmonic overtone pad with liquid underwater shimmer & <3.2 kHz warmth."""
    n = int(round(dur * SR))
    t = np.arange(n, dtype=np.float64) / SR
    out = np.zeros((n, 2), dtype=np.float64)
    # Liquid gently drifting harmonic pairs
    ratios = [(1.0, 1.0), (2.0, 0.36), (3.003, 0.14), (4.006, 0.05)]
    for ratio, amp in ratios:
        if freq * ratio > 3200.0:
            continue
        drift_l = 1.0 + 0.0018 * np.sin(2.0 * math.pi * 0.27 * t + rng.uniform(0, 6.28))
        drift_r = 1.0 + 0.0018 * np.sin(2.0 * math.pi * 0.31 * t + rng.uniform(0, 6.28))
        pl = 2.0 * math.pi * np.cumsum(freq * ratio * drift_l) / SR
        pr = 2.0 * math.pi * np.cumsum(freq * ratio * drift_r) / SR
        out[:, 0] += amp * np.sin(pl)
        out[:, 1] += amp * np.sin(pr)

    att = np.sin(0.5 * math.pi * np.clip(t / 0.85, 0.0, 1.0))
    rel = np.sin(0.5 * math.pi * np.clip((dur - t) / 1.15, 0.0, 1.0))
    out *= (att * rel)[:, None]
    out = signal.sosfilt(signal.butter(2, 3100.0, btype="lowpass", fs=SR, output="sos"), out, axis=0)
    out /= max(float(np.max(np.abs(out))), 1e-9)
    # Apply gentle stereo tilt toward target pan
    ang = (np.clip(pan, -1.0, 1.0) + 1.0) * (math.pi * 0.25)
    out[:, 0] *= math.cos(ang) * 1.414
    out[:, 1] *= math.sin(ang) * 1.414
    return out * vel


def synth_pipe_organ_celestial(
    freq: float,
    dur: float,
    vel: float,
    rng: np.random.Generator,
    pan: float = 0.0,
) -> np.ndarray:
    """
    Classical cathedral pipe organ (Bourdon 16' + Principal 8' + Flute 4' + gentle soft strings)
    for solemn Style E Dyson Swarm majesty (ZERO harsh cyber synth!).
    """
    n = int(round(dur * SR))
    t = np.arange(n, dtype=np.float64) / SR
    out = np.zeros((n, 2), dtype=np.float64)
    # Organ flue pipe ranks with subtle natural pipe wind instability
    ranks = [
        (0.5, 0.35),   # Bourdon 16'
        (1.0, 1.00),   # Principal 8'
        (2.0, 0.42),   # Octave 4'
        (3.0, 0.16),   # Nazard 2-2/3'
        (4.0, 0.08),   # Fifteenth 2'
        (6.0, 0.025),  # Soft tierce/quint upper air
    ]
    for r_mul, amp in ranks:
        f_r = freq * r_mul
        if f_r > 4800.0:
            continue
        wob_l = 1.0 + 0.0012 * np.sin(2.0 * math.pi * 0.38 * t + rng.uniform(0, 6.28))
        wob_r = 1.0 + 0.0012 * np.sin(2.0 * math.pi * 0.43 * t + rng.uniform(0, 6.28))
        pl = 2.0 * math.pi * np.cumsum(f_r * wob_l) / SR
        pr = 2.0 * math.pi * np.cumsum(f_r * wob_r) / SR
        out[:, 0] += amp * np.sin(pl)
        out[:, 1] += amp * np.sin(pr)

    # Subtle organ pipe chiff breath at note onset
    chiff = signal.sosfilt(
        signal.butter(2, [max(180.0, freq * 1.4), min(3200.0, freq * 4.5)], btype="bandpass", fs=SR, output="sos"),
        rng.standard_normal(n) * np.exp(-t / 0.055),
    )
    chiff /= max(float(np.max(np.abs(chiff))), 1e-9)
    out += stereo_pan(0.06 * chiff, pan)

    att = np.sin(0.5 * math.pi * np.clip(t / 0.70, 0.0, 1.0))
    rel = np.sin(0.5 * math.pi * np.clip((dur - t) / 1.10, 0.0, 1.0))
    out *= (att * rel)[:, None]
    out = signal.sosfilt(signal.butter(2, 4000.0, btype="lowpass", fs=SR, output="sos"), out, axis=0)
    out /= max(float(np.max(np.abs(out))), 1e-9)
    ang = (np.clip(pan, -1.0, 1.0) + 1.0) * (math.pi * 0.25)
    out[:, 0] *= math.cos(ang) * 1.414
    out[:, 1] *= math.sin(ang) * 1.414
    return out * vel


def normalize_loop_stem(stereo: np.ndarray, target_lufs: float, ceil_dbtp: float = -3.0) -> np.ndarray:
    """Remove DC, normalize to exact ITU-R BS.1770-4 LUFS, and soft-protect True Peak."""
    x = remove_dc(stereo)
    cur = integrated_lufs(x, SR)
    gain = 10.0 ** ((target_lufs - cur) / 20.0)
    x = x * gain
    if true_peak_dbtp(x) > ceil_dbtp:
        x = soft_ceiling_limiter(x, ceiling_db=ceil_dbtp)
        # Re-trim LUFS cleanly after limiting if shifted
        cur2 = integrated_lufs(x, SR)
        if abs(cur2 - target_lufs) > 0.25:
            g2 = 10.0 ** ((target_lufs - cur2) / 20.0)
            if true_peak_dbtp(x * g2) <= ceil_dbtp + 0.5:
                x = x * g2
    return x


def normalize_oneshot(stereo: np.ndarray, target_peak_dbfs: float = -5.0) -> np.ndarray:
    """Remove DC, apply smooth 2ms head/12ms tail safety taper, and peak-normalize <= -3 dBFS."""
    x = remove_dc(stereo)
    n = x.shape[0]
    w_in = min(int(0.002 * SR), n // 8)
    w_out = min(int(0.015 * SR), n // 4)
    if w_in > 1:
        x[:w_in] *= np.linspace(0.0, 1.0, w_in)[:, None]
    if w_out > 1:
        x[-w_out:] *= np.linspace(1.0, 0.0, w_out)[:, None]
    pk = max(float(np.max(np.abs(x))), 1e-9)
    x = x * (10.0 ** (target_peak_dbfs / 20.0) / pk)
    tp = true_peak_dbtp(x)
    if tp > -3.0:
        x *= 10.0 ** ((-3.2 - tp) / 20.0)
    return x


# ---------------------------------------------------------------------------
# 8 Seamless Looping Stems (4 Music + 4 Prime-Length Ambience)
# ---------------------------------------------------------------------------

def build_land_bronze_music_16s(seed: int = 1001) -> np.ndarray:
    """
    16.0 s (4 bars @ 60 BPM) Land Bronze Harbor Music Stem:
    Warm ancient D-pentatonic silk plucked strings + mellow bamboo woodwind sustain.
    Exact 4-bar chord cycle: D5 (0-4s) | C5/9 (4-8s) | G5 (8-12s) | Asus4 (12-16s).
    """
    rng = np.random.default_rng(seed)
    T = 16.0
    n_loop = int(round(T * SR))
    ext = np.zeros((int(round((T + 4.5) * SR)), 2), dtype=np.float64)

    # Warm bamboo woodwind sustained anchor phrases (one per bar)
    wind_notes = [
        (0.00, "D3", 3.9, 0.42, -0.25),
        (4.00, "C3", 3.9, 0.40, -0.20),
        (8.00, "G3", 3.9, 0.42, +0.22),
        (12.00, "A3", 3.85, 0.40, +0.15),
        # Soft answering upper flute motif on bars 2 and 4
        (5.00, "E4", 2.6, 0.26, +0.35),
        (13.00, "D4", 2.7, 0.28, -0.32),
    ]
    for t0, note, dur, vel, pan in wind_notes:
        add_event(ext, synth_bamboo_woodwind(NOTE_HZ[note], dur, vel, rng, pan=pan), t0)

    # Ancient silk plucked-string arpeggio + graceful pastoral pentatonic melody
    pluck_score = [
        # Bar 1: D5
        (0.00, "D3", 3.2, 0.72, -0.30, 0.55), (0.50, "A3", 2.4, 0.46, +0.18, 0.60),
        (1.00, "D4", 2.5, 0.62, +0.32, 0.65), (1.50, "E4", 2.0, 0.44, -0.10, 0.62),
        (2.00, "A4", 2.8, 0.58, +0.25, 0.68), (2.75, "G4", 1.9, 0.42, -0.22, 0.58),
        (3.25, "E4", 2.1, 0.46, +0.12, 0.60),
        # Bar 2: C5/9
        (4.00, "C3", 3.2, 0.70, -0.32, 0.54), (4.50, "G3", 2.4, 0.46, +0.20, 0.58),
        (5.00, "D4", 2.6, 0.60, +0.28, 0.64), (5.50, "E4", 2.1, 0.44, -0.15, 0.62),
        (6.00, "G4", 2.7, 0.56, +0.30, 0.66), (6.75, "E4", 1.9, 0.40, -0.24, 0.56),
        (7.50, "D4", 2.0, 0.45, +0.10, 0.58),
        # Bar 3: G5
        (8.00, "G2", 3.4, 0.74, -0.28, 0.52), (8.50, "D3", 2.4, 0.48, +0.16, 0.56),
        (9.00, "G3", 2.5, 0.58, +0.24, 0.62), (9.50, "A3", 2.1, 0.45, -0.18, 0.60),
        (10.00, "D4", 2.8, 0.64, +0.34, 0.68), (10.75, "E4", 2.0, 0.44, -0.12, 0.62),
        (11.50, "D4", 1.9, 0.42, +0.22, 0.58),
        # Bar 4: Asus4 -> smooth resolution back to D at t=0
        (12.00, "A2", 3.4, 0.72, -0.30, 0.54), (12.50, "E3", 2.4, 0.46, +0.18, 0.58),
        (13.00, "A3", 2.5, 0.58, +0.26, 0.62), (13.50, "C4", 2.0, 0.46, -0.16, 0.60),
        (14.00, "G4", 2.6, 0.58, +0.28, 0.66), (14.75, "E4", 2.1, 0.48, -0.14, 0.60),
        (15.50, "A3", 2.2, 0.44, +0.12, 0.56),
    ]
    for t0, note, dur, vel, pan, bri in pluck_score:
        add_event(ext, synth_silk_plucked_string(NOTE_HZ[note], dur, vel, rng, brightness=bri, pan=pan), t0)

    # Gentle natural wood-hall reverb & exact circular tail folding!
    ext_rev = apply_stereo_hall_reverb(ext, SR, rt60=1.8, wet=0.30, lp_hz=4400.0, rng_seed=seed + 7)
    loop = fold_seamless_loop(ext_rev, n_loop)
    return normalize_loop_stem(loop, target_lufs=-18.0, ceil_dbtp=-3.5)


def build_land_iron_layer_16s(seed: int = 1002) -> np.ndarray:
    """
    16.0 s (4 bars @ 60 BPM) Land Iron Era Overlay Stem:
    PHASE-LOCKED 1:1 to `land_bronze_music_16s` (exact same 4-bar harmonic & downbeat grid)!
    Adds stately bowed cello bass fifths, cast-bronze bianzhong ceremonial bells,
    and restrained deep frame-drum gravity pulses on downbeats.
    """
    rng = np.random.default_rng(seed)
    T = 16.0
    n_loop = int(round(T * SR))
    ext = np.zeros((int(round((T + 4.5) * SR)), 2), dtype=np.float64)

    # Stately bowed cello fifths locked to exact bar boundaries 0, 4, 8, 12 s
    cello_bars = [
        (0.0, "D2", "A2", 4.15, 0.62),
        (4.0, "C2", "G2", 4.15, 0.60),
        (8.0, "G2", "D3", 4.15, 0.62),
        (12.0, "A2", "E3", 4.15, 0.60),
    ]
    for t0, root, fifth, dur, vel in cello_bars:
        add_event(ext, synth_bowed_cello_section(NOTE_HZ[root], dur, vel, rng, pan=-0.18), t0)
        add_event(ext, synth_bowed_cello_section(NOTE_HZ[fifth], dur, vel * 0.68, rng, pan=+0.18), t0 + 0.04)

    # Ceremonial cast-bronze bianzhong bells locked to downbeats & stately half-bar accents
    bell_score = [
        (0.00, "D3", 3.6, 0.56, -0.35),
        (2.00, "A3", 2.8, 0.34, +0.30),
        (4.00, "C3", 3.6, 0.52, -0.30),
        (6.00, "G3", 2.8, 0.32, +0.34),
        (8.00, "G3", 3.6, 0.54, -0.32),
        (10.00, "D4", 2.8, 0.34, +0.28),
        (12.00, "A3", 3.6, 0.56, -0.28),
        (14.00, "E4", 2.8, 0.32, +0.32),
    ]
    for t0, note, dur, vel, pan in bell_score:
        add_event(ext, synth_bronze_bianzhong_bell(NOTE_HZ[note], dur, vel, rng, pan=pan), t0)

    # Restrained deep frame drum pulses locked strictly to beats 0, 2, 4, 6, 8, 10, 12, 14
    for bar in range(4):
        tb = bar * 4.0
        add_event(ext, synth_frame_drum(64.0, 0.65, 0.68, rng, pan=0.0), tb + 0.0)
        add_event(ext, synth_frame_drum(74.0, 0.50, 0.34, rng, pan=-0.12), tb + 2.0)
        add_event(ext, synth_frame_drum(70.0, 0.45, 0.28, rng, pan=+0.12), tb + 3.5)

    ext_rev = apply_stereo_hall_reverb(ext, SR, rt60=2.1, wet=0.32, lp_hz=3800.0, rng_seed=seed + 7)
    loop = fold_seamless_loop(ext_rev, n_loop)
    return normalize_loop_stem(loop, target_lufs=-18.0, ceil_dbtp=-3.5)


def build_ocean_basin_music_20s(seed: int = 1003) -> np.ndarray:
    """
    20.0 s (5 slow bars @ 60 BPM) Deep-Sea Current Trade Port Music Stem:
    Ethereal underwater harmonic overtone pads + crystalline liquid harp chimes +
    deep slow abyssal bass pulse (strictly zero harsh high frequencies).
    """
    rng = np.random.default_rng(seed)
    T = 20.0
    n_loop = int(round(T * SR))
    ext = np.zeros((int(round((T + 4.5) * SR)), 2), dtype=np.float64)

    # Slow ethereal A-minor / Dorian underwater harmonic tide (5 x 4s bars)
    pads = [
        (0.0,  ["A2", "E3", "B3"], 4.8, 0.52),
        (4.0,  ["F2", "C3", "A3"], 4.8, 0.50),
        (8.0,  ["G2", "D3", "B3"], 4.8, 0.50),
        (12.0, ["D2", "A2", "E3"], 4.8, 0.52),
        (16.0, ["E2", "B2", "G3"], 4.8, 0.48),
    ]
    for t0, chord, dur, vel in pads:
        for idx, note in enumerate(chord):
            pan = -0.35 + 0.35 * idx
            add_event(ext, synth_underwater_glass_pad(NOTE_HZ[note], dur, vel * (1.0 - 0.12 * idx), rng, pan=pan), t0 + 0.08 * idx)

    # Delicate bioluminescent underwater chime ripples (low-passed < 2.6 kHz)
    ripples = [
        (1.0, "E4", -0.40), (2.5, "G4", +0.35), (5.5, "C4", -0.25), (7.0, "E4", +0.42),
        (9.5, "D4", -0.35), (11.0, "A4", +0.30), (13.5, "E4", -0.30), (15.0, "D4", +0.25),
        (17.5, "B3", -0.22), (18.8, "E4", +0.36),
    ]
    for t0, note, pan in ripples:
        ch = synth_bronze_bianzhong_bell(NOTE_HZ[note], 3.2, 0.30, rng, pan=pan)
        ch = signal.sosfilt(signal.butter(2, 2400.0, btype="lowpass", fs=SR, output="sos"), ch, axis=0)
        add_event(ext, ch, t0)

    # Deep slow submarine pulse every 2.5 s (8 gentle pulses in 20 s)
    for k in range(8):
        tp = k * 2.5
        n_p = int(round(1.6 * SR))
        tt = np.arange(n_p, dtype=np.float64) / SR
        fp = 55.0 if k % 2 == 0 else 49.0
        pulse = np.sin(2.0 * math.pi * fp * tt) * np.sin(math.pi * np.clip(tt / 1.6, 0.0, 1.0)) ** 2.2
        add_event(ext, stereo_pan(pulse * 0.46, 0.0), tp)

    ext_rev = apply_stereo_hall_reverb(ext, SR, rt60=2.6, wet=0.38, lp_hz=2600.0, rng_seed=seed + 7)
    loop = fold_seamless_loop(ext_rev, n_loop)
    return normalize_loop_stem(loop, target_lufs=-18.0, ceil_dbtp=-3.5)


def build_space_dyson_music_24s(seed: int = 1004) -> np.ndarray:
    """
    24.0 s (6 slow bars @ 60 BPM) Space Dyson Swarm & Elevator Music Stem:
    Solemn classical cathedral pipe-organ open fifths & octaves + lush slow orchestral
    string ensemble pad in D Lydian/Dorian grand cadence (ZERO cyber EDM!).
    """
    rng = np.random.default_rng(seed)
    T = 24.0
    n_loop = int(round(T * SR))
    ext = np.zeros((int(round((T + 4.5) * SR)), 2), dtype=np.float64)

    # Majestic 6-bar classical space-opera progression (4s per bar = 24s)
    prog = [
        (0.0,  ["D2", "A2", "D3", "A3"], 4.8, 0.56),
        (4.0,  ["C2", "G2", "D3", "G3"], 4.8, 0.52),
        (8.0,  ["G2", "D3", "A3", "D4"], 4.8, 0.54),
        (12.0, ["E2", "B2", "E3", "B3"], 4.8, 0.50),
        (16.0, ["F2", "C3", "G3", "C4"], 4.8, 0.52),
        (20.0, ["A2", "E3", "A3", "D4"], 4.8, 0.54),
    ]
    for t0, notes, dur, vel in prog:
        # Pipe organ foundation (root + fifth + octave)
        for idx, nt in enumerate(notes):
            pan = -0.36 + 0.24 * idx
            add_event(ext, synth_pipe_organ_celestial(NOTE_HZ[nt], dur, vel * (0.95 - 0.14 * idx), rng, pan=pan), t0)
        # Warm bowed orchestral string swell doubling middle fifth
        add_event(ext, synth_bowed_cello_section(NOTE_HZ[notes[1]], dur, vel * 0.42, rng, pan=-0.25), t0 + 0.15)
        add_event(ext, synth_bowed_cello_section(NOTE_HZ[notes[2]], dur, vel * 0.36, rng, pan=+0.25), t0 + 0.25)

    # Rare high celestial chime harmonics marking grand astronomical scale
    for t0, nt, pan in [(2.0, "A4", +0.42), (10.0, "D5", -0.40), (18.0, "G4", +0.38)]:
        add_event(ext, synth_bronze_bianzhong_bell(NOTE_HZ[nt], 3.8, 0.20, rng, pan=pan), t0)

    ext_rev = apply_stereo_hall_reverb(ext, SR, rt60=3.4, wet=0.40, lp_hz=3800.0, rng_seed=seed + 7)
    loop = fold_seamless_loop(ext_rev, n_loop)
    return normalize_loop_stem(loop, target_lufs=-18.0, ceil_dbtp=-3.5)


# ---------------------------------------------------------------------------
# 4 Prime-Length Anti-Fatigue Ambience Stems (23s, 19s, 29s, 31s)
# ---------------------------------------------------------------------------

def build_land_harbor_ambience_23s(seed: int = 2001) -> np.ndarray:
    """23.0 s Prime-Length River Harbor Ambience: water lapping pilings + breeze + distant timber hull creaks."""
    rng = np.random.default_rng(seed)
    T = 23.0
    n = int(round(T * SR))
    t = np.arange(n, dtype=np.float64) / SR

    # Periodic stereo river water wash (L/R decorrelated exact periodic RFFT bands!)
    w_low_l = make_periodic_noise_band(T, SR, 55.0, 420.0, 1.35, rng)
    w_low_r = make_periodic_noise_band(T, SR, 55.0, 420.0, 1.35, rng)
    w_lap_l = make_periodic_noise_band(T, SR, 380.0, 2600.0, 0.95, rng)
    w_lap_r = make_periodic_noise_band(T, SR, 380.0, 2600.0, 0.95, rng)
    breeze_l = make_periodic_noise_band(T, SR, 180.0, 1400.0, 1.15, rng)
    breeze_r = make_periodic_noise_band(T, SR, 180.0, 1400.0, 1.15, rng)

    # Exact integer-cycle non-harmonic wave swell LFOs (C-infinity periodic modulo 23.0 s!)
    swell_l = 0.68 + 0.20 * np.sin(2 * math.pi * 3 * t / T + 0.4) + 0.12 * np.sin(2 * math.pi * 7 * t / T + 1.9)
    swell_r = 0.68 + 0.20 * np.sin(2 * math.pi * 4 * t / T + 1.2) + 0.12 * np.sin(2 * math.pi * 5 * t / T + 2.7)
    breeze_env = 0.55 + 0.30 * np.sin(2 * math.pi * 2 * t / T + 0.8) + 0.15 * np.sin(2 * math.pi * 5 * t / T + 3.1)

    bed = np.column_stack([
        0.55 * w_low_l * swell_l + 0.30 * w_lap_l * (swell_l ** 1.4) + 0.22 * breeze_l * breeze_env,
        0.55 * w_low_r * swell_r + 0.30 * w_lap_r * (swell_r ** 1.4) + 0.22 * breeze_r * breeze_env,
    ])

    # Add gentle discrete water slaps & distant timber piling creaks via circular tail folding
    ext = np.zeros((int(round((T + 2.5) * SR)), 2), dtype=np.float64)
    # 14 soft wooden piling water laps distributed irregularly across [0.5, 22.0]
    for k in range(14):
        tl = rng.uniform(0.6, T - 0.8)
        pan = rng.uniform(-0.75, 0.75)
        nl = int(round(0.28 * SR))
        tt = np.arange(nl, dtype=np.float64) / SR
        lap = signal.sosfilt(
            signal.butter(2, [220.0, 1400.0], btype="bandpass", fs=SR, output="sos"),
            rng.standard_normal(nl),
        ) * np.sin(math.pi * np.clip(tt / 0.28, 0.0, 1.0)) ** 2 * np.exp(-tt / 0.11)
        lap /= max(float(np.max(np.abs(lap))), 1e-9)
        add_event(ext, stereo_pan(lap * rng.uniform(0.14, 0.26), pan), tl)

    # 3 subtle distant wooden hull creaks
    for tc, pan in [(4.2, -0.55), (12.8, +0.48), (19.1, -0.30)]:
        cr = build_evt_ship_hull_creak(seed + int(tc * 100), raw=True) * 0.18
        add_event(ext, cr, tc)

    out = bed + fold_seamless_loop(ext, n)
    return normalize_loop_stem(out, target_lufs=-24.0, ceil_dbtp=-6.0)


def build_land_foundry_ambience_19s(seed: int = 2002) -> np.ndarray:
    """19.0 s Prime-Length Iron Foundry Ambience: rhythmic leather bellows + distant thermal furnace hum + ember pops."""
    rng = np.random.default_rng(seed)
    T = 19.0
    n = int(round(T * SR))
    t = np.arange(n, dtype=np.float64) / SR

    # Deep continuous furnace draft roar (periodic)
    roar_l = make_periodic_noise_band(T, SR, 42.0, 320.0, 1.45, rng)
    roar_r = make_periodic_noise_band(T, SR, 42.0, 320.0, 1.45, rng)
    bellows_air_l = make_periodic_noise_band(T, SR, 180.0, 1350.0, 1.05, rng)
    bellows_air_r = make_periodic_noise_band(T, SR, 180.0, 1350.0, 1.05, rng)

    # 5 exact periodic bellows strokes across 19.0 s (3.8 s per stroke -> organic breathy swell!)
    b_env = 0.22 + 0.78 * (0.5 + 0.5 * np.sin(2 * math.pi * 5 * t / T - 0.5)) ** 2.6
    r_env = 0.78 + 0.22 * np.sin(2 * math.pi * 2 * t / T + 0.6)

    bed = np.column_stack([
        0.65 * roar_l * r_env + 0.36 * bellows_air_l * b_env,
        0.65 * roar_r * r_env + 0.36 * bellows_air_r * b_env,
    ])

    # Faint hearth ember crackles (soft low-level, wrapped circularly)
    ext = np.zeros((int(round((T + 1.5) * SR)), 2), dtype=np.float64)
    for _ in range(28):
        te = rng.uniform(0.3, T - 0.3)
        ne = int(round(0.035 * SR))
        tt = np.arange(ne, dtype=np.float64) / SR
        pop = signal.sosfilt(
            signal.butter(2, [900.0, 3200.0], btype="bandpass", fs=SR, output="sos"),
            rng.standard_normal(ne),
        ) * np.exp(-tt / 0.006)
        pop /= max(float(np.max(np.abs(pop))), 1e-9)
        add_event(ext, stereo_pan(pop * rng.uniform(0.06, 0.14), rng.uniform(-0.7, 0.7)), te)

    out = bed + fold_seamless_loop(ext, n)
    return normalize_loop_stem(out, target_lufs=-24.0, ceil_dbtp=-6.0)


def build_ocean_current_ambience_29s(seed: int = 2003) -> np.ndarray:
    """29.0 s Prime-Length Deep-Sea Current Ambience: low-passed abyssal swell + spatialized Minnaert-physics bubbles."""
    rng = np.random.default_rng(seed)
    T = 29.0
    n = int(round(T * SR))
    t = np.arange(n, dtype=np.float64) / SR

    # Deep underwater current pressure swell (strictly low-passed < 650 Hz!)
    cur_l = make_periodic_noise_band(T, SR, 35.0, 480.0, 1.55, rng)
    cur_r = make_periodic_noise_band(T, SR, 35.0, 480.0, 1.55, rng)
    mid_l = make_periodic_noise_band(T, SR, 220.0, 1200.0, 1.25, rng)
    mid_r = make_periodic_noise_band(T, SR, 220.0, 1200.0, 1.25, rng)

    sw_l = 0.64 + 0.24 * np.sin(2 * math.pi * 2 * t / T + 0.3) + 0.12 * np.sin(2 * math.pi * 5 * t / T + 2.1)
    sw_r = 0.64 + 0.24 * np.sin(2 * math.pi * 3 * t / T + 1.5) + 0.12 * np.sin(2 * math.pi * 4 * t / T + 0.9)

    bed = np.column_stack([
        0.74 * cur_l * sw_l + 0.18 * mid_l * (sw_l ** 1.3),
        0.74 * cur_r * sw_r + 0.18 * mid_r * (sw_r ** 1.3),
    ])

    # 36 spatialized Minnaert resonant water bubbles (upward chirp physics f(t) = f0 * (1 + alpha*t))
    ext = np.zeros((int(round((T + 2.0) * SR)), 2), dtype=np.float64)
    for _ in range(36):
        tb = rng.uniform(0.5, T - 0.5)
        f0 = rng.uniform(320.0, 1150.0)
        dur_b = rng.uniform(0.045, 0.11)
        nb = int(round(dur_b * SR))
        tt = np.arange(nb, dtype=np.float64) / SR
        f_inst = f0 * (1.0 + 1.45 * (tt / dur_b))
        ph = 2.0 * math.pi * np.cumsum(f_inst) / SR
        bub = np.sin(ph) * np.sin(math.pi * tt / dur_b) * np.exp(-tt / (dur_b * 0.42))
        add_event(ext, stereo_pan(bub * rng.uniform(0.08, 0.22), rng.uniform(-0.85, 0.85)), tb)

    ext_rev = apply_stereo_hall_reverb(ext, SR, rt60=1.6, wet=0.35, lp_hz=2000.0, rng_seed=seed + 5)
    out = bed + fold_seamless_loop(ext_rev, n)
    return normalize_loop_stem(out, target_lufs=-24.0, ceil_dbtp=-6.0)


def build_space_hull_ambience_31s(seed: int = 2004) -> np.ndarray:
    """31.0 s Prime-Length Dyson/Orbital Hull Ambience: restrained ceramic-titanium low resonance & faint solar hum."""
    rng = np.random.default_rng(seed)
    T = 31.0
    n = int(round(T * SR))
    t = np.arange(n, dtype=np.float64) / SR

    # Ultra-low restrained orbital structural hum (integer harmonics of 1/31 Hz -> mathematically exact period!)
    k1 = round(54.0 * T)
    k2 = round(81.0 * T)
    k3 = round(108.0 * T)
    hum_l = (
        0.55 * np.sin(2 * math.pi * k1 * t / T + 0.1)
        + 0.26 * np.sin(2 * math.pi * k2 * t / T + 1.2)
        + 0.14 * np.sin(2 * math.pi * k3 * t / T + 2.4)
    )
    hum_r = (
        0.55 * np.sin(2 * math.pi * (k1 + 1) * t / T + 0.8)
        + 0.26 * np.sin(2 * math.pi * k2 * t / T + 1.9)
        + 0.14 * np.sin(2 * math.pi * (k3 - 1) * t / T + 0.3)
    )

    # Restrained filtered solar-corona plasma air bed
    sol_l = make_periodic_noise_band(T, SR, 120.0, 950.0, 1.40, rng)
    sol_r = make_periodic_noise_band(T, SR, 120.0, 950.0, 1.40, rng)
    sw_l = 0.65 + 0.25 * np.sin(2 * math.pi * 2 * t / T + 0.5) + 0.10 * np.sin(2 * math.pi * 3 * t / T + 2.0)
    sw_r = 0.65 + 0.25 * np.sin(2 * math.pi * 3 * t / T + 1.7) + 0.10 * np.sin(2 * math.pi * 2 * t / T + 0.2)

    out = np.column_stack([
        0.48 * hum_l * sw_l + 0.38 * sol_l * sw_l,
        0.48 * hum_r * sw_r + 0.38 * sol_r * sw_r,
    ])
    return normalize_loop_stem(out, target_lufs=-24.0, ceil_dbtp=-6.0)


# ---------------------------------------------------------------------------
# 8 Activity One-Shot Event Synthesizers
# ---------------------------------------------------------------------------

def build_evt_crate_drop_wood(seed: int = 3001) -> np.ndarray:
    rng = np.random.default_rng(seed)
    dur = 1.15
    n = int(round(dur * SR))
    t = np.arange(n, dtype=np.float64) / SR
    out = np.zeros((n, 2), dtype=np.float64)

    # Primary heavy wooden crate drop + slight secondary corner bounce (+92 ms)
    for t_hit, amp, f_sc in [(0.015, 1.0, 1.0), (0.108, 0.34, 1.14)]:
        nh = int(round(0.45 * SR))
        tt = np.arange(nh, dtype=np.float64) / SR
        # Hollow timber box modes (98, 162, 245, 385 Hz)
        wood = (
            0.80 * np.sin(2 * math.pi * 98.0 * f_sc * tt) * np.exp(-tt / 0.055)
            + 0.52 * np.sin(2 * math.pi * 162.0 * f_sc * tt + 0.4) * np.exp(-tt / 0.040)
            + 0.30 * np.sin(2 * math.pi * 248.0 * f_sc * tt + 1.1) * np.exp(-tt / 0.025)
        )
        imp = signal.sosfilt(
            signal.butter(2, [140.0, 1650.0], btype="bandpass", fs=SR, output="sos"),
            rng.standard_normal(nh),
        ) * np.exp(-tt / 0.016)
        imp /= max(float(np.max(np.abs(imp))), 1e-9)
        sig = (wood + 0.45 * imp) * np.clip(tt / 0.002, 0.0, 1.0)
        add_event(out, stereo_pan(sig * amp, -0.15 if t_hit < 0.05 else +0.10), t_hit)

    out = apply_stereo_hall_reverb(out, SR, rt60=0.85, wet=0.22, lp_hz=2600.0, rng_seed=seed + 1)
    return normalize_oneshot(out, target_peak_dbfs=-5.0)


def build_evt_ship_hull_creak(seed: int = 3002, raw: bool = False) -> np.ndarray:
    rng = np.random.default_rng(seed)
    dur = 1.65
    n = int(round(dur * SR))
    t = np.arange(n, dtype=np.float64) / SR

    # Stick-slip wooden timber friction pulse train sweeping slowly 42 Hz -> 24 Hz -> 56 Hz
    f_slip = 38.0 - 15.0 * np.sin(math.pi * t / dur) + 18.0 * (t / dur) ** 2
    ph = 2.0 * math.pi * np.cumsum(f_slip) / SR
    # Smooth band-limited stick-slip impulse series
    exc = np.maximum(np.sin(ph), 0.0) ** 4.0 - 0.18
    exc += 0.12 * rng.standard_normal(n)

    # Resonant oak hull body filter bank (195 Hz, 340 Hz, 580 Hz)
    y = np.zeros(n, dtype=np.float64)
    for fc, q, g in [(195.0, 7.0, 0.70), (345.0, 9.0, 0.55), (590.0, 8.0, 0.35)]:
        b, a = signal.iirpeak(fc, q, fs=SR)
        y += g * signal.lfilter(b, a, exc)
    y = signal.sosfilt(signal.butter(2, [110.0, 1450.0], btype="bandpass", fs=SR, output="sos"), y)
    env = np.sin(math.pi * np.clip(t / dur, 0.0, 1.0)) ** 1.4
    out = stereo_pan(y * env, -0.22)
    out = apply_stereo_hall_reverb(out, SR, rt60=0.9, wet=0.20, lp_hz=2200.0, rng_seed=seed + 1)
    if raw:
        return out / max(float(np.max(np.abs(out))), 1e-9)
    return normalize_oneshot(out, target_peak_dbfs=-5.5)


def build_evt_anvil_strike(seed: int = 3003) -> np.ndarray:
    rng = np.random.default_rng(seed)
    dur = 1.95
    n = int(round(dur * SR))
    t = np.arange(n, dtype=np.float64) / SR

    # Crisp forged-iron anvil modal ring (inharmonic metallic steel modes)
    modes = [
        (695.0, 0.62, 0.58), (1382.0, 0.85, 0.72), (2068.0, 0.56, 0.50),
        (2945.0, 0.34, 0.34), (4120.0, 0.18, 0.22),
    ]
    sig = np.zeros(n, dtype=np.float64)
    for f, amp, tau in modes:
        sig += amp * np.sin(2 * math.pi * f * t + rng.uniform(0, 6.28)) * np.exp(-t / tau)

    # Hammer impact metallic clang burst + wooden anvil-block low thump
    thump = 0.45 * np.sin(2 * math.pi * 135.0 * t) * np.exp(-t / 0.032)
    clang = signal.sosfilt(
        signal.butter(2, [900.0, 5200.0], btype="bandpass", fs=SR, output="sos"),
        rng.standard_normal(n),
    ) * np.exp(-t / 0.012)
    clang /= max(float(np.max(np.abs(clang))), 1e-9)

    sig = (sig + thump + 0.55 * clang) * np.clip(t / 0.0012, 0.0, 1.0)
    out = stereo_pan(sig, +0.18)
    out = apply_stereo_hall_reverb(out, SR, rt60=1.25, wet=0.28, lp_hz=4800.0, rng_seed=seed + 1)
    return normalize_oneshot(out, target_peak_dbfs=-5.0)


def build_evt_furnace_flare(seed: int = 3004) -> np.ndarray:
    rng = np.random.default_rng(seed)
    dur = 2.15
    n = int(round(dur * SR))
    t = np.arange(n, dtype=np.float64) / SR

    raw_l = rng.standard_normal(n)
    raw_r = rng.standard_normal(n)
    low_l = signal.sosfilt(signal.butter(2, [45.0, 260.0], btype="bandpass", fs=SR, output="sos"), raw_l)
    low_r = signal.sosfilt(signal.butter(2, [45.0, 260.0], btype="bandpass", fs=SR, output="sos"), raw_r)
    whoosh_l = signal.sosfilt(signal.butter(2, [240.0, 1450.0], btype="bandpass", fs=SR, output="sos"), raw_l)
    whoosh_r = signal.sosfilt(signal.butter(2, [240.0, 1450.0], btype="bandpass", fs=SR, output="sos"), raw_r)

    env_low = (1.0 - np.exp(-t / 0.14)) * np.exp(-np.maximum(t - 0.35, 0.0) / 0.65)
    env_mid = (1.0 - np.exp(-t / 0.07)) * np.exp(-np.maximum(t - 0.18, 0.0) / 0.42)
    out = np.column_stack([
        0.72 * low_l * env_low + 0.48 * whoosh_l * env_mid,
        0.72 * low_r * env_low + 0.48 * whoosh_r * env_mid,
    ])
    out = apply_stereo_hall_reverb(out, SR, rt60=1.1, wet=0.24, lp_hz=2600.0, rng_seed=seed + 1)
    return normalize_oneshot(out, target_peak_dbfs=-5.0)


def build_evt_swimmer_glide(seed: int = 3005) -> np.ndarray:
    rng = np.random.default_rng(seed)
    dur = 1.95
    n = int(round(dur * SR))
    t = np.arange(n, dtype=np.float64) / SR

    # Smooth hydrodynamic fin/wing wake sweep passing left -> right
    w_l = signal.sosfilt(signal.butter(2, [70.0, 520.0], btype="bandpass", fs=SR, output="sos"), rng.standard_normal(n))
    w_r = signal.sosfilt(signal.butter(2, [70.0, 520.0], btype="bandpass", fs=SR, output="sos"), rng.standard_normal(n))
    env = np.sin(math.pi * np.clip(t / 1.65, 0.0, 1.0)) ** 1.8
    pan_curve = np.linspace(-0.65, +0.65, n)
    ang = (pan_curve + 1.0) * (math.pi * 0.25)
    out = np.column_stack([w_l * env * np.cos(ang), w_r * env * np.sin(ang)])

    # Soft trailing Minnaert bubble cluster
    for k in range(8):
        tb = 0.25 + k * 0.14 + rng.uniform(-0.02, 0.02)
        f0 = rng.uniform(360.0, 920.0)
        db = 0.075
        nb = int(round(db * SR))
        tt = np.arange(nb, dtype=np.float64) / SR
        ph = 2 * math.pi * np.cumsum(f0 * (1.0 + 1.35 * tt / db)) / SR
        bub = np.sin(ph) * np.sin(math.pi * tt / db) * np.exp(-tt / 0.032)
        add_event(out, stereo_pan(bub * 0.16, -0.4 + 0.11 * k), tb)

    out = apply_stereo_hall_reverb(out, SR, rt60=1.5, wet=0.32, lp_hz=1800.0, rng_seed=seed + 1)
    return normalize_oneshot(out, target_peak_dbfs=-5.5)


def build_evt_beacon_chime(seed: int = 3006) -> np.ndarray:
    """U1 Deep-Sea Current Ring Beacon activation: warm underwater harmonic chord."""
    rng = np.random.default_rng(seed)
    dur = 2.75
    n = int(round(dur * SR))
    out = np.zeros((n, 2), dtype=np.float64)

    for idx, (nt, dt, pan) in enumerate([("D3", 0.02, -0.25), ("A3", 0.16, +0.25), ("E4", 0.30, 0.0)]):
        ch = synth_bronze_bianzhong_bell(NOTE_HZ[nt], dur - dt - 0.05, 0.72 - 0.12 * idx, rng, pan=pan)
        add_event(out, ch, dt)

    # Underwater acoustic absorption low-pass (< 2.5 kHz)
    out = signal.sosfilt(signal.butter(2, 2400.0, btype="lowpass", fs=SR, output="sos"), out, axis=0)
    out = apply_stereo_hall_reverb(out, SR, rt60=2.2, wet=0.38, lp_hz=2200.0, rng_seed=seed + 1)
    return normalize_oneshot(out, target_peak_dbfs=-5.0)


def build_evt_climber_lock(seed: int = 3007) -> np.ndarray:
    """Space Elevator orbital climber precision mechanical clamp lock."""
    rng = np.random.default_rng(seed)
    dur = 1.75
    n = int(round(dur * SR))
    out = np.zeros((n, 2), dtype=np.float64)

    # Double mechanical detent engagement (0.04s primary clamp + 0.24s secondary lock bolt)
    for t_hit, f_base, amp in [(0.04, 82.0, 1.0), (0.24, 128.0, 0.65)]:
        nh = int(round(0.60 * SR))
        tt = np.arange(nh, dtype=np.float64) / SR
        thud = np.sin(2 * math.pi * f_base * (1.0 + 0.4 * np.exp(-tt / 0.015)) * tt) * np.exp(-tt / 0.09)
        ring = (
            0.35 * np.sin(2 * math.pi * 460.0 * tt) * np.exp(-tt / 0.14)
            + 0.22 * np.sin(2 * math.pi * 890.0 * tt) * np.exp(-tt / 0.08)
        )
        click = signal.sosfilt(
            signal.butter(2, [450.0, 2900.0], btype="bandpass", fs=SR, output="sos"),
            rng.standard_normal(nh),
        ) * np.exp(-tt / 0.008)
        click /= max(float(np.max(np.abs(click))), 1e-9)
        add_event(out, stereo_pan((thud + ring + 0.42 * click) * amp, 0.0), t_hit)

    out = apply_stereo_hall_reverb(out, SR, rt60=1.35, wet=0.26, lp_hz=3200.0, rng_seed=seed + 1)
    return normalize_oneshot(out, target_peak_dbfs=-5.0)


def build_evt_dyson_sector_deploy(seed: int = 3008) -> np.ndarray:
    """Monumental Dyson collector sector deployment: low truss unfold + solemn harmonic fifth resonance."""
    rng = np.random.default_rng(seed)
    dur = 3.35
    n = int(round(dur * SR))
    t = np.arange(n, dtype=np.float64) / SR
    out = np.zeros((n, 2), dtype=np.float64)

    # Low megastructure mechanical deploy swell
    rum_l = signal.sosfilt(signal.butter(2, [38.0, 220.0], btype="bandpass", fs=SR, output="sos"), rng.standard_normal(n))
    rum_r = signal.sosfilt(signal.butter(2, [38.0, 220.0], btype="bandpass", fs=SR, output="sos"), rng.standard_normal(n))
    r_env = np.sin(math.pi * np.clip(t / 1.8, 0.0, 1.0)) ** 1.5
    out += np.column_stack([rum_l * r_env, rum_r * r_env]) * 0.42

    # Solemn resonant open-fifth lock-in chord (D2 + A2 + D3 + A3)
    for idx, (nt, dt, pan) in enumerate([("D2", 0.25, -0.35), ("A2", 0.42, +0.35), ("D3", 0.58, -0.18), ("A3", 0.72, +0.18)]):
        add_event(out, synth_pipe_organ_celestial(NOTE_HZ[nt], 2.55, 0.55 - 0.08 * idx, rng, pan=pan), dt)

    # Tactile mechanical latch lock at 0.65 s
    add_event(out, synth_bronze_bianzhong_bell(NOTE_HZ["D3"], 2.3, 0.32, rng, pan=0.0), 0.65)

    out = apply_stereo_hall_reverb(out, SR, rt60=2.4, wet=0.36, lp_hz=3600.0, rng_seed=seed + 1)
    return normalize_oneshot(out, target_peak_dbfs=-5.0)


# ---------------------------------------------------------------------------
# 2 Deliberate Negative Counterexamples (QA Detector Self-Tests!)
# ---------------------------------------------------------------------------

def build_ce_a1_1_hard_cut_click(seed: int = 9001) -> np.ndarray:
    """
    CE-A1-1_HardCutClick (8.0 s):
    Deliberately cuts a rising continuous harmonic tone mid-phase at a non-zero
    crossing & unequal amplitude (+0.42 -> -0.19 jump at seam) WITHOUT tail folding!
    Proves Step 2 seam auditor catches sample jump (>0.002), RMS jump (>0.5 dB), and >4 kHz click!
    """
    T = 8.0
    n = int(round(T * SR))
    t = np.arange(n, dtype=np.float64) / SR
    # Non-integer cycle frequency + linear ramp so s[-1] != s[0] and RMS jumps sharply at seam!
    amp_ramp = np.linspace(0.14, 0.46, n)
    sig = amp_ramp * (
        0.75 * np.sin(2.0 * math.pi * 220.37 * t + 0.85)
        + 0.32 * np.sin(2.0 * math.pi * 440.74 * t + 1.40)
        + 0.14 * np.sin(2.0 * math.pi * 881.48 * t + 0.30)
    )
    # Ensure exact severe non-zero seam step
    return np.column_stack([sig, sig * 0.96])


def build_ce_a1_2_clipping_and_loop_drift(iron_16s: np.ndarray, foundry_19s: np.ndarray) -> np.ndarray:
    """
    CE-A1-2_ClippingAndLoopDrift (16.0 s):
    Deliberately constructs a faulty Iron Era + Foundry overlay shifted by +180 ms
    (breaking phase-lock against `land_bronze_music_16s`) AND overdriven by +13 dB into
    hard digital clipping! Proves Step 2 catches clipping (>0 samples, TP > -1 dBTP) AND +180 ms beat drift!
    """
    shift_samp = int(round(0.180 * SR))
    iron_drifted = np.roll(iron_16s, shift_samp, axis=0)
    foundry_16s = foundry_19s[: iron_16s.shape[0]]
    hot_mix = (1.35 * iron_drifted + 0.85 * foundry_16s) * (10.0 ** (13.0 / 20.0))
    return np.clip(hot_mix, -1.0, 1.0)


def encode_web_ogg(wav_path: Path, ogg_path: Path, bitrate: str):
    ogg_path.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-i", str(wav_path),
        "-c:a", "libopus", "-b:a", bitrate, "-vbr", "on", "-application", "audio",
        str(ogg_path),
    ]
    subprocess.run(cmd, check=True)


def find_optimal_circular_seam(stems: list, sr: int = SR) -> int:
    """
    Because every loop stem is already mathematically circularly continuous
    (via circular reverb-tail folding / exact periodic RFFT), any circular roll
    `np.roll(x, -k, axis=0)` produces the exact same infinite audio loop.
    Find the natural steady-energy, low-slope seam index `k` minimizing both
    cross-seam sample jump max(|x[k] - x[k-1]|) and 10 ms pre/post RMS delta
    simultaneously across all phase-locked stems in `stems` (no artificial dips!).
    """
    n = stems[0].shape[0]
    w10 = int(round(0.010 * sr))

    # Vectorized exact 10 ms rolling RMS for every sample in each stem (circularly padded!)
    rms_pre_list = []
    rms_post_list = []
    jump_list = []
    for x in stems:
        # Cross-seam jump if cut is placed right before index k: |x[k] - x[k-1]|
        j = np.max(np.abs(x - np.roll(x, 1, axis=0)), axis=1)
        jump_list.append(j)
        # Circularly padded squared energy (L+R mean)
        e = np.mean(x ** 2, axis=1)
        e_pad = np.concatenate([e[-w10:], e, e[:w10]])
        csum = np.concatenate([[0.0], np.cumsum(e_pad)])
        # Pre-seam 10 ms window [k - w10, k) -> index in e_pad is [k, k + w10)
        e_pre = (csum[w10 : w10 + n] - csum[0:n]) / w10
        # Post-seam 10 ms window [k, k + w10) -> index in e_pad is [w10 + k, 2*w10 + k)
        e_post = (csum[2 * w10 : 2 * w10 + n] - csum[w10 : w10 + n]) / w10
        rms_pre_list.append(np.sqrt(np.maximum(e_pre, 1e-12)))
        rms_post_list.append(np.sqrt(np.maximum(e_post, 1e-12)))

    # Worst-case jump and worst-case 10ms RMS dB delta across all phase-locked stems at each cut k
    worst_jump = np.max(np.vstack(jump_list), axis=0)
    worst_rms_db = np.max(
        np.vstack([np.abs(20.0 * np.log10(rp / rq)) for rp, rq in zip(rms_post_list, rms_pre_list)]),
        axis=0,
    )
    # Require non-silent musical/ambient bridge (avoid cutting in dead silence if any)
    min_energy = np.min(np.vstack(rms_pre_list), axis=0)
    med_energy = float(np.median(min_energy))
    valid = (worst_jump <= 0.0012) & (worst_rms_db <= 0.25) & (min_energy >= 0.15 * med_energy)

    score = (worst_jump / 0.001) ** 2 + (worst_rms_db / 0.25) ** 2
    if np.any(valid):
        masked = np.where(valid, score, 1e18)
        best_k = int(np.argmin(masked))
    else:
        best_k = int(np.argmin(score))
    return best_k


def main():
    t0 = time.perf_counter()
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", required=True)
    args = ap.parse_args()

    out_dir = Path(args.out_dir).resolve()
    wav_dir = out_dir / "assets" / "wav_masters"
    ogg_dir = out_dir / "assets" / "web_ogg"
    data_dir = out_dir / "data"
    for d in (wav_dir, ogg_dir, data_dir):
        d.mkdir(parents=True, exist_ok=True)

    # Synthesize all 8 seamless loop stems + align circular cut points cleanly
    # (Bronze + Iron share EXACT same circular shift so beat phase-lock stays 0.0 ms!)
    bronze_16s_raw = build_land_bronze_music_16s(seed=1001)
    iron_16s_raw = build_land_iron_layer_16s(seed=1002)
    k_land_pair = find_optimal_circular_seam([bronze_16s_raw, iron_16s_raw], SR)
    bronze_16s = np.roll(bronze_16s_raw, -k_land_pair, axis=0)
    iron_16s = np.roll(iron_16s_raw, -k_land_pair, axis=0)

    def align_single(arr):
        k = find_optimal_circular_seam([arr], SR)
        return np.roll(arr, -k, axis=0)

    ocean_20s = align_single(build_ocean_basin_music_20s(seed=1003))
    space_24s = align_single(build_space_dyson_music_24s(seed=1004))

    amb_harbor_23s = align_single(build_land_harbor_ambience_23s(seed=2001))
    amb_foundry_19s = align_single(build_land_foundry_ambience_19s(seed=2002))
    amb_ocean_29s = align_single(build_ocean_current_ambience_29s(seed=2003))
    amb_space_31s = align_single(build_space_hull_ambience_31s(seed=2004))

    catalog = [
        # (stem_id, category, biome, era, loop_sec, bitrate, synthesis_method, seed, array)
        ("land_bronze_music_16s",   "music_loop",    "land",  "bronze", 16.0, "96k", "Karplus-Strong silk plucked strings + bamboo woodwind formants + stereo hall reverb (circular tail fold)", 1001, bronze_16s),
        ("land_iron_layer_16s",     "music_loop",    "land",  "iron",   16.0, "96k", "Phase-locked bowed cello fifths + cast-bronze bianzhong modal bells + frame drum + hall reverb (circular tail fold)", 1002, iron_16s),
        ("ocean_basin_music_20s",   "music_loop",    "ocean", "base",   20.0, "96k", "Ethereal underwater harmonic overtone pads + low-passed chimes + deep submarine pulse (circular tail fold)", 1003, ocean_20s),
        ("space_dyson_music_24s",   "music_loop",    "space", "dyson",  24.0, "96k", "Classical cathedral pipe-organ open fifths/octaves + orchestral string swell (circular tail fold)", 1004, space_24s),

        ("land_harbor_ambience_23s",  "ambience_loop", "land",  "bronze", 23.0, "64k", "Periodic RFFT river wave wash + multi-prime LFO swells + timber piling laps & distant hull creaks", 2001, amb_harbor_23s),
        ("land_foundry_ambience_19s", "ambience_loop", "land",  "iron",   19.0, "64k", "Periodic RFFT furnace thermal draft + 5-cycle leather bellows airflow + soft hearth ember pops", 2002, amb_foundry_19s),
        ("ocean_current_ambience_29s","ambience_loop", "ocean", "base",   29.0, "64k", "Periodic RFFT deep-sea current swell (<650 Hz) + 36 spatialized Minnaert resonant water bubbles", 2003, amb_ocean_29s),
        ("space_hull_ambience_31s",   "ambience_loop", "space", "dyson",  31.0, "64k", "Exact-period orbital hull ceramic/titanium sub-resonance + restrained solar-corona air shimmer", 2004, amb_space_31s),

        ("evt_crate_drop_wood",     "activity_oneshot", "land",  "bronze", 1.15, "64k", "Hollow wooden box modal impact + secondary timber bounce + short room reflection", 3001, build_evt_crate_drop_wood(3001)),
        ("evt_ship_hull_creak",     "activity_oneshot", "land",  "bronze", 1.65, "64k", "Stick-slip wooden friction pulse train through oak hull triple formant resonator", 3002, build_evt_ship_hull_creak(3002)),
        ("evt_anvil_strike",        "activity_oneshot", "land",  "iron",   1.95, "64k", "High-Q cast-steel anvil inharmonic modal ring + hammer transient + block thump", 3003, build_evt_anvil_strike(3003)),
        ("evt_furnace_flare",       "activity_oneshot", "land",  "iron",   2.15, "64k", "Dual-band thermal combustion air surge + low hearth roar", 3004, build_evt_furnace_flare(3004)),
        ("evt_swimmer_glide",       "activity_oneshot", "ocean", "base",   1.95, "64k", "Stereo-panned hydrodynamic underwater fin wake sweep + trailing Minnaert bubble cluster", 3005, build_evt_swimmer_glide(3005)),
        ("evt_beacon_chime",        "activity_oneshot", "ocean", "u1",     2.75, "64k", "U1 current-ring beacon harmonic triad bell passed through underwater absorption filter", 3006, build_evt_beacon_chime(3006)),
        ("evt_climber_lock",        "activity_oneshot", "space", "h5e",    1.75, "64k", "Double-detent orbital clamp hydraulic thump + ceramic-steel latch resonance", 3007, build_evt_climber_lock(3007)),
        ("evt_dyson_sector_deploy", "activity_oneshot", "space", "h8",     3.35, "64k", "Low megastructure truss unfold rumble + solemn pipe-organ open-fifth lock resonance", 3008, build_evt_dyson_sector_deploy(3008)),

        ("CE-A1-1_HardCutClick",         "counterexample", "qa", "negative", 8.0,  "96k", "DELIBERATE NEGATIVE CE: non-zero-crossing hard-cut rising tone for loop seam click detector verification", 9001, build_ce_a1_1_hard_cut_click(9001)),
        ("CE-A1-2_ClippingAndLoopDrift", "counterexample", "qa", "negative", 16.0, "96k", "DELIBERATE NEGATIVE CE: +13 dB hard-clipped Iron+Foundry overload + 180 ms beat drift against Bronze base", 9002, build_ce_a1_2_clipping_and_loop_drift(iron_16s, amb_foundry_19s)),
    ]

    entries = []
    web_bytes_by_biome = {"land": 0, "ocean": 0, "space": 0, "qa": 0}
    wav_bytes_total = 0
    web_bytes_prod_total = 0

    for sid, cat, biome, era, dur_s, br, method, seed, arr in catalog:
        wp = wav_dir / f"{sid}.wav"
        op = ogg_dir / f"{sid}.ogg"
        write_wav_stereo_pcm16(wp, arr, SR)
        encode_web_ogg(wp, op, bitrate=br)

        w_bytes = wp.stat().st_size
        o_bytes = op.stat().st_size
        wav_bytes_total += w_bytes
        web_bytes_by_biome[biome] += o_bytes
        if cat != "counterexample":
            web_bytes_prod_total += o_bytes

        rec = {
            "stem_id": sid,
            "category": cat,
            "biome": biome,
            "era_or_state": era,
            "duration_sec": round(arr.shape[0] / SR, 4),
            "samples": int(arr.shape[0]),
            "sample_rate_hz": SR,
            "channels": 2,
            "seed": seed,
            "synthesis_method": method,
            "opus_bitrate": br,
            "wav_rel": f"assets/wav_masters/{sid}.wav",
            "wav_bytes": w_bytes,
            "wav_sha256": sha256_file(wp),
            "ogg_rel": f"assets/web_ogg/{sid}.ogg",
            "ogg_bytes": o_bytes,
            "ogg_sha256": sha256_file(op),
            "pre_encode_lufs": round(integrated_lufs(arr, SR), 2),
            "pre_encode_true_peak_dbtp": round(true_peak_dbtp(arr), 2),
            "pre_encode_sample_peak_dbfs": round(sample_peak_dbfs(arr), 2),
        }
        entries.append(rec)
        print(f"[SYNTH] {sid:30s} | {rec['duration_sec']:5.2f}s | LUFS={rec['pre_encode_lufs']:+6.2f} | TP={rec['pre_encode_true_peak_dbtp']:+6.2f} dBTP | OGG={o_bytes:7,d} B", flush=True)

    manifest = {
        "schema": "starfire.a1.step1_synthesis_manifest.v1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "elapsed_sec": round(time.perf_counter() - t0, 2),
        "sample_rate_hz": SR,
        "pcm_format": "16-bit signed stereo PCM WAV",
        "web_codec": "Ogg Opus (libopus, 48 kHz native, exact 0-sample delta)",
        "license": "Project Original — MIT / CC BY 4.0 (Zero Third-Party Audio Samples)",
        "counts": {
            "total_assets": len(entries),
            "production_stems": sum(1 for e in entries if e["category"] != "counterexample"),
            "music_loops": sum(1 for e in entries if e["category"] == "music_loop"),
            "ambience_loops": sum(1 for e in entries if e["category"] == "ambience_loop"),
            "activity_oneshots": sum(1 for e in entries if e["category"] == "activity_oneshot"),
            "counterexamples": sum(1 for e in entries if e["category"] == "counterexample"),
        },
        "size_summary_bytes": {
            "wav_masters_total_bytes": wav_bytes_total,
            "web_ogg_production_total_bytes": web_bytes_prod_total,
            "web_ogg_production_kib": round(web_bytes_prod_total / 1024.0, 2),
            "web_ogg_by_biome_bytes": web_bytes_by_biome,
            "web_ogg_by_biome_kib": {k: round(v / 1024.0, 2) for k, v in web_bytes_by_biome.items()},
        },
        "prime_lcm_nonrepeat_periods_sec": {
            "land_bronze_music16_amb23": 368,
            "land_iron_music16_amb23_foundry19": 6992,
            "ocean_music20_amb29": 580,
            "space_music24_amb31": 744,
        },
        "assets": entries,
    }
    (data_dir / "a1_step1_synthesis_manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print("=== A1 STEP 1 SYNTHESIS COMPLETE ===")
    print(json.dumps(manifest["size_summary_bytes"], indent=2))


if __name__ == "__main__":
    main()
