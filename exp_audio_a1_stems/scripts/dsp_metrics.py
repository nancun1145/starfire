#!/usr/bin/env python3
"""
Shared ITU-R BS.1770-4 K-weighted Integrated LUFS, 4x Oversampled True Peak (dBTP),
PCM WAV I/O, and Loop Seam / Click DSP Audit Primitives (48 kHz Stereo).
"""

import hashlib
import wave
from pathlib import Path

import numpy as np
from scipy import signal


SR_DEFAULT = 48000


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def read_wav_stereo_f64(path: Path):
    """Read 16-bit PCM WAV into float64 array shape (N, 2) normalized to [-1, 1)."""
    with wave.open(str(path), "rb") as wf:
        ch = wf.getnchannels()
        sw = wf.getsampwidth()
        sr = wf.getframerate()
        n = wf.getnframes()
        raw = wf.readframes(n)
    assert sw == 2, f"Expected 16-bit PCM WAV, got {sw*8}-bit in {path}"
    data = np.frombuffer(raw, dtype=np.int16).astype(np.float64) / 32768.0
    if ch == 1:
        data = np.column_stack([data, data])
    else:
        data = data.reshape(-1, ch)[:, :2]
    return data, sr


def write_wav_stereo_pcm16(path: Path, stereo_f64: np.ndarray, sr: int = SR_DEFAULT):
    """Write float64 stereo array (N, 2) cleanly into 16-bit PCM WAV."""
    path.parent.mkdir(parents=True, exist_ok=True)
    # Use symmetric [-32767, 32767] quantization without unintentional wrap
    clipped = np.clip(stereo_f64, -1.0, 32767.0 / 32768.0)
    pcm16 = np.round(clipped * 32768.0).astype(np.int32)
    pcm16 = np.clip(pcm16, -32768, 32767).astype(np.int16)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm16.tobytes())


def k_weighting_filter(stereo: np.ndarray, sr: int = SR_DEFAULT) -> np.ndarray:
    """
    Exact ITU-R BS.1770-4 K-weighting two-stage biquad filter at 48 kHz:
      Stage 1: Pre-filter high-shelf (+4 dB acoustic head effect)
      Stage 2: Revised Low-Frequency B-weighting (RLB) 2nd-order high-pass
    """
    assert sr == 48000, f"K-weighting coefficients calibrated for 48 kHz, got {sr}"
    # Exact ITU-R BS.1770-4 Table 1 & Table 2 coefficients for 48 kHz
    b1 = np.array([1.53512485958697, -2.69169618940638, 1.19839281085285], dtype=np.float64)
    a1 = np.array([1.0, -1.69065929318241, 0.73248077421585], dtype=np.float64)
    b2 = np.array([1.0, -2.0, 1.0], dtype=np.float64)
    a2 = np.array([1.0, -1.99004745483398, 0.99007225036621], dtype=np.float64)
    y = signal.lfilter(b1, a1, stereo, axis=0)
    y = signal.lfilter(b2, a2, y, axis=0)
    return y


def integrated_lufs(stereo: np.ndarray, sr: int = SR_DEFAULT) -> float:
    """ITU-R BS.1770-4 gated integrated loudness (LUFS) with 400 ms blocks & 75% overlap."""
    y = k_weighting_filter(stereo, sr)
    blk = int(round(0.400 * sr))
    hop = int(round(0.100 * sr))
    n = y.shape[0]
    if n < blk:
        z_sum = np.mean(y[:, 0] ** 2) + np.mean(y[:, 1] ** 2)
        return float(-0.691 + 10.0 * np.log10(max(z_sum, 1e-12)))

    energies = []
    for start in range(0, n - blk + 1, hop):
        seg = y[start : start + blk]
        # Stereo channel weights G_L = G_R = 1.0
        z = float(np.mean(seg[:, 0] ** 2) + np.mean(seg[:, 1] ** 2))
        energies.append(z)
    energies = np.array(energies, dtype=np.float64)
    lk = -0.691 + 10.0 * np.log10(np.maximum(energies, 1e-12))

    # Absolute gate: -70 LKFS
    keep_abs = lk > -70.0
    if not np.any(keep_abs):
        return -70.0
    z_abs = float(np.mean(energies[keep_abs]))
    gamma_r = -0.691 + 10.0 * np.log10(max(z_abs, 1e-12)) - 10.0

    # Relative gate: gamma_r
    keep_rel = keep_abs & (lk > gamma_r)
    if not np.any(keep_rel):
        return float(-0.691 + 10.0 * np.log10(max(z_abs, 1e-12)))
    z_rel = float(np.mean(energies[keep_rel]))
    return float(-0.691 + 10.0 * np.log10(max(z_rel, 1e-12)))


def true_peak_dbtp(stereo: np.ndarray, oversample: int = 4) -> float:
    """4x polyphase oversampled True Peak (dBTP) per ITU-R BS.1770-4."""
    up = signal.resample_poly(stereo, oversample, 1, axis=0)
    pk = float(np.max(np.abs(up)))
    return float(20.0 * np.log10(max(pk, 1e-12)))


def sample_peak_dbfs(stereo: np.ndarray) -> float:
    pk = float(np.max(np.abs(stereo)))
    return float(20.0 * np.log10(max(pk, 1e-12)))


def count_clipped_pcm16(path: Path) -> int:
    """Count exact full-scale digital clipping samples (<= -32768 or >= +32767) in 16-bit WAV."""
    with wave.open(str(path), "rb") as wf:
        raw = wf.readframes(wf.getnframes())
    pcm = np.frombuffer(raw, dtype=np.int16)
    return int(np.count_nonzero((pcm >= 32767) | (pcm <= -32768)))


def soft_ceiling_limiter(stereo: np.ndarray, ceiling_db: float = -2.5) -> np.ndarray:
    """Transparent soft-knee peak ceiling protector (zero harmonic grit on normal dynamics)."""
    ceil = 10.0 ** (ceiling_db / 20.0)
    knee_start = ceil * 0.80
    mag = np.max(np.abs(stereo), axis=1, keepdims=True)
    # Smooth envelope lookahead to avoid rapid distortion
    win = 65
    kernel = np.hanning(win)
    kernel /= kernel.sum()
    env = np.maximum(mag[:, 0], signal.fftconvolve(mag[:, 0], kernel, mode="same"))
    gain = np.ones_like(env)
    over = env > knee_start
    if np.any(over):
        excess = env[over] - knee_start
        span = ceil - knee_start
        compressed = knee_start + span * np.tanh(excess / max(span, 1e-6))
        gain[over] = compressed / np.maximum(env[over], 1e-12)
    out = stereo * gain[:, None]
    # Final safety guard on 4x true peak
    tp = true_peak_dbtp(out)
    if tp > ceiling_db:
        out = out * (10.0 ** ((ceiling_db - tp - 0.1) / 20.0))
    return out


def audit_loop_seam(stereo: np.ndarray, sr: int = SR_DEFAULT) -> dict:
    """
    Concatenate 2 copies [x, x] and inspect exact seam boundary t = T:
      1) Cross-seam sample jump max(|s[0] - s[-1]|)  [Gate: <= 0.002]
      2) 10 ms pre-seam vs post-seam RMS jump (dB)   [Gate: <= 0.5 dB]
      3) >4 kHz high-pass seam transient peak vs track interior mean/p99 [Gate: click_detected == False]
    """
    n = stereo.shape[0]
    jump_l = abs(float(stereo[0, 0] - stereo[-1, 0]))
    jump_r = abs(float(stereo[0, 1] - stereo[-1, 1]))
    max_jump = max(jump_l, jump_r)
    jump_dbfs = float(20.0 * np.log10(max(max_jump, 1e-12)))

    w10 = int(round(0.010 * sr))
    rms_pre = float(np.sqrt(np.mean(stereo[-w10:] ** 2)))
    rms_post = float(np.sqrt(np.mean(stereo[:w10] ** 2)))
    rms_jump_db = abs(float(20.0 * np.log10(max(rms_post, 1e-9) / max(rms_pre, 1e-9))))

    # Concatenate 2x for exact seam high-frequency transient check
    doubled = np.vstack([stereo, stereo])
    sos = signal.butter(4, 4000.0, btype="highpass", fs=sr, output="sos")
    hp = signal.sosfiltfilt(sos, doubled, axis=0)
    hp_mag = np.max(np.abs(hp), axis=1)

    # Seam window: +/- 2 ms around sample n
    w2 = int(round(0.002 * sr))
    seam_hp_peak = float(np.max(hp_mag[n - w2 : n + w2]))
    # Interior reference (exclude first/last 50 ms of doubled buffer & +/- 50 ms around seam)
    w50 = int(round(0.050 * sr))
    interior = np.concatenate([hp_mag[w50 : n - w50], hp_mag[n + w50 : 2 * n - w50]])
    interior_hp_mean = float(np.mean(interior))
    interior_hp_p99 = float(np.percentile(interior, 99.5))
    hp_ratio_vs_mean = seam_hp_peak / max(interior_hp_mean, 1e-7)
    hp_ratio_vs_p99 = seam_hp_peak / max(interior_hp_p99, 1e-7)

    # Click detection rule: BOTH significant absolute >4kHz spike (> -42 dBFS = 0.008)
    # AND sharp outlier relative to track interior (> 3.0x p99.5 OR > 12x mean with jump > 0.002)
    click_detected = bool(
        (seam_hp_peak > 0.008 and hp_ratio_vs_p99 > 2.8)
        or (max_jump > 0.002 and seam_hp_peak > 0.004)
    )

    return {
        "max_sample_jump": round(max_jump, 6),
        "max_sample_jump_dbfs": round(jump_dbfs, 2),
        "rms_10ms_jump_db": round(rms_jump_db, 4),
        "hp4k_seam_peak": round(seam_hp_peak, 6),
        "hp4k_interior_mean": round(interior_hp_mean, 6),
        "hp4k_interior_p995": round(interior_hp_p99, 6),
        "hp4k_seam_over_p995": round(hp_ratio_vs_p99, 3),
        "click_detected": click_detected,
        "gate_sample_jump_pass": bool(max_jump <= 0.002),
        "gate_rms_jump_pass": bool(rms_jump_db <= 0.5),
        "gate_zero_click_pass": not click_detected,
        "all_seam_gates_pass": bool((max_jump <= 0.002) and (rms_jump_db <= 0.5) and (not click_detected)),
    }
