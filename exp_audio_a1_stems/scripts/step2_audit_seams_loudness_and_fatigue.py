#!/usr/bin/env python3
"""
Starfire 05 · A1 Step 2: Comprehensive Quantitative Audio Engineering Audit:
  1. Seamless loop seam audit (all 8 loop WAVs + PyAV Web OGG verification + CE-A1-1 catch)
  2. ITU-R BS.1770-4 LUFS, 4x True Peak (dBTP), zero-clipping & full-load mix headroom
     (plus independent ffmpeg ebur128 cross-check & CE-A1-2 clipping + beat-drift catch)
  3. Phase-lock beat-sync cross-correlation (land_bronze vs land_iron vs CE-A1-2)
  4. 60-second spectral-envelope autocorrelation anti-fatigue test
     (Naive 8s Sync Loop vs Prime-Length Adaptive Multi-Layer Mixes)
"""

import argparse
import json
import re
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

import av
import numpy as np
from scipy import signal

from dsp_metrics import (
    SR_DEFAULT,
    audit_loop_seam,
    count_clipped_pcm16,
    integrated_lufs,
    read_wav_stereo_f64,
    sample_peak_dbfs,
    true_peak_dbtp,
)

SR = SR_DEFAULT


def ffmpeg_ebur128_check(wav_path: Path) -> dict:
    """Independent ITU-R BS.1770-4 cross-verification using ffmpeg ebur128 filter."""
    cmd = [
        "ffmpeg", "-hide_banner", "-nostats", "-i", str(wav_path),
        "-filter_complex", "ebur128=peak=true", "-f", "null", "-",
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, check=True)
    txt = res.stderr
    m_i = re.findall(r"I:\s*([-+]?\d+\.\d+)\s*LUFS", txt)
    m_tp = re.findall(r"Peak:\s*([-+]?\d+\.\d+)\s*dBFS", txt)
    return {
        "ffmpeg_lufs": float(m_i[-1]) if m_i else None,
        "ffmpeg_true_peak_dbtp": float(m_tp[-1]) if m_tp else None,
    }


def verify_ogg_via_pyav(ogg_path: Path, expected_samples: int, expected_sr: int = SR) -> dict:
    """Independently decode Web Ogg Opus via PyAV verifying exact sample count, channels & sr."""
    with av.open(str(ogg_path)) as c:
        st = c.streams.audio[0]
        chunks = [f.to_ndarray() for f in c.decode(audio=0)]
        arr = np.concatenate(chunks, axis=-1)
        # PyAV returns (channels, samples) float32 or planar
        if arr.ndim == 2 and arr.shape[0] <= 2:
            stereo = arr.T.astype(np.float64)
        else:
            stereo = arr.reshape(-1, 2).astype(np.float64)
        nsamp = stereo.shape[0]
        tp = true_peak_dbtp(stereo)
        lufs = integrated_lufs(stereo, st.rate)
        return {
            "sample_rate_hz": int(st.rate),
            "channels": int(st.channels),
            "decoded_samples": int(nsamp),
            "sample_delta_vs_wav": int(nsamp - expected_samples),
            "ogg_lufs": round(lufs, 2),
            "ogg_true_peak_dbtp": round(tp, 2),
            "pyav_exact_length_pass": bool(nsamp == expected_samples and st.rate == expected_sr and st.channels == 2),
        }


def compute_onset_envelope(stereo: np.ndarray, sr: int = SR, hop_ms: float = 10.0) -> np.ndarray:
    """Half-wave rectified spectral-flux / transient onset envelope (10 ms resolution)."""
    mono = 0.5 * (stereo[:, 0] + stereo[:, 1])
    hop = int(round(hop_ms * 1e-3 * sr))
    nperseg = hop * 4
    _, _, Zxx = signal.stft(mono, fs=sr, nperseg=nperseg, noverlap=nperseg - hop)
    mag = np.log1p(10.0 * np.abs(Zxx))
    flux = np.maximum(np.diff(mag, axis=1, prepend=mag[:, :1]), 0.0).mean(axis=0)
    # Remove slow baseline & standardize
    flux = flux - np.mean(flux)
    sd = float(np.std(flux))
    return flux / max(sd, 1e-9)


def measure_circular_beat_lag_ms(ref_stereo: np.ndarray, test_stereo: np.ndarray, hop_ms: float = 10.0, max_lag_ms: float = 500.0):
    """Measure circular cross-correlation onset lag in ms between two same-length loops."""
    e1 = compute_onset_envelope(ref_stereo, SR, hop_ms=hop_ms)
    e2 = compute_onset_envelope(test_stereo, SR, hop_ms=hop_ms)
    n = min(len(e1), len(e2))
    e1, e2 = e1[:n], e2[:n]
    max_k = int(round(max_lag_ms / hop_ms))
    best_lag = 0
    best_corr = -1e9
    corr_at_zero = float(np.dot(e1, e2) / n)
    for k in range(-max_k, max_k + 1):
        # Positive k means e2 is delayed (shifted right) relative to e1
        c = float(np.dot(e1, np.roll(e2, -k)) / n)
        if c > best_corr:
            best_corr = c
            best_lag = k
    return {
        "best_lag_ms": round(best_lag * hop_ms, 1),
        "corr_at_best_lag": round(best_corr, 4),
        "corr_at_zero_lag": round(corr_at_zero, 4),
    }


def spectral_envelope_autocorr(stereo_60s: np.ndarray, sr: int = SR, hop_sec: float = 0.10, max_lag_sec: float = 45.0):
    """
    Compute 24-band log-energy spectral envelope over 60 s and return normalized
    multi-band autocorrelation R(tau) for tau in [0, max_lag_sec].
    """
    mono = 0.5 * (stereo_60s[:, 0] + stereo_60s[:, 1])
    hop = int(round(hop_sec * sr))
    nperseg = hop * 2
    f, _, Zxx = signal.stft(mono, fs=sr, nperseg=nperseg, noverlap=nperseg - hop)
    pwr = np.abs(Zxx) ** 2  # (F, T)
    # Group into 24 log-spaced perceptual bands (40 Hz .. 12 kHz)
    edges = np.geomspace(40.0, 12000.0, 25)
    bands = []
    for i in range(24):
        m = (f >= edges[i]) & (f < edges[i + 1])
        if np.any(m):
            bands.append(np.log10(np.mean(pwr[m], axis=0) + 1e-10))
    B = np.vstack(bands)  # (24, T)
    B = B - np.mean(B, axis=1, keepdims=True)
    # Total variance across bands
    denom = float(np.sum(B ** 2)) + 1e-12
    T_frames = B.shape[1]
    max_lag = min(int(round(max_lag_sec / hop_sec)), T_frames - 10)
    lags_sec = []
    r_vals = []
    for k in range(0, max_lag + 1):
        # Unbiased-style overlap normalization so high lags aren't artificially depressed
        a = B[:, : T_frames - k]
        b = B[:, k:]
        num = float(np.sum(a * b))
        den = float(np.sqrt(np.sum(a ** 2) * np.sum(b ** 2))) + 1e-12
        lags_sec.append(round(k * hop_sec, 2))
        r_vals.append(round(num / den, 4))
    r_arr = np.array(r_vals, dtype=np.float64)
    l_arr = np.array(lags_sec, dtype=np.float64)
    win_2_45 = l_arr >= 2.0
    win_4_45 = l_arr >= 4.0
    peak_idx = int(np.argmax(r_arr[win_2_45]))
    peak_lag = float(l_arr[win_2_45][peak_idx])
    peak_r = float(r_arr[win_2_45][peak_idx])
    mean_pos_r = float(np.mean(np.maximum(r_arr[win_4_45], 0.0)))
    return {
        "lags_sec": lags_sec,
        "r_values": r_vals,
        "peak_autocorr_2_to_45s": round(peak_r, 4),
        "peak_lag_sec": round(peak_lag, 2),
        "mean_positive_autocorr_4_to_45s": round(mean_pos_r, 4),
    }


def tile_to_len(stereo: np.ndarray, n_target: int) -> np.ndarray:
    reps = (n_target // stereo.shape[0]) + 2
    return np.tile(stereo, (reps, 1))[:n_target]


def scatter_poisson_events(
    buf: np.ndarray,
    events_list: list,
    mean_interval_sec: float,
    seed: int,
    gain_range=(0.38, 0.58),
):
    """Schedule activity one-shots on Poisson intervals with subtle pitch/gain/pan micro-variants."""
    rng = np.random.default_rng(seed)
    n_total = buf.shape[0]
    t = rng.uniform(1.2, 3.0)
    dur_s = n_total / SR
    while t < dur_s - 3.5:
        ev = events_list[int(rng.integers(0, len(events_list)))]
        # Micro-pitch shift +/- 4% via linear resampling for organic non-repetition
        rate = rng.uniform(0.96, 1.04)
        n_new = int(round(ev.shape[0] / rate))
        idx = np.linspace(0, ev.shape[0] - 1, n_new)
        ev_v = np.column_stack([np.interp(idx, np.arange(ev.shape[0]), ev[:, 0]),
                                np.interp(idx, np.arange(ev.shape[0]), ev[:, 1])])
        g = rng.uniform(*gain_range)
        # Optional slight stereo swap/width tweak
        if rng.random() < 0.5:
            ev_v = ev_v[:, ::-1]
        i0 = int(round(t * SR))
        i1 = min(i0 + ev_v.shape[0], n_total)
        buf[i0:i1] += ev_v[: i1 - i0] * g
        t += float(rng.exponential(mean_interval_sec)) + 1.4


def main():
    t0 = time.perf_counter()
    ap = argparse.ArgumentParser()
    ap.add_argument("--exp-dir", required=True)
    args = ap.parse_args()

    exp_dir = Path(args.exp_dir).resolve()
    manifest = json.loads((exp_dir / "data" / "a1_step1_synthesis_manifest.json").read_text(encoding="utf-8"))

    wavs = {}
    stem_audits = []

    print("[Step 2] Auditing all 18 stems (seams, LUFS, True Peak, clipping, PyAV OGG, ffmpeg ebur128)...", flush=True)
    for item in manifest["assets"]:
        sid = item["stem_id"]
        cat = item["category"]
        wp = exp_dir / item["wav_rel"]
        op = exp_dir / item["ogg_rel"]

        stereo, sr = read_wav_stereo_f64(wp)
        assert sr == SR
        wavs[sid] = stereo

        lufs = round(integrated_lufs(stereo, sr), 2)
        tp = round(true_peak_dbtp(stereo), 2)
        pk = round(sample_peak_dbfs(stereo), 2)
        clipped = count_clipped_pcm16(wp)
        pyav_ogg = verify_ogg_via_pyav(op, expected_samples=stereo.shape[0], expected_sr=SR)

        # Independent ffmpeg ebur128 check on all loop stems and counterexamples
        ff_ebur = ffmpeg_ebur128_check(wp) if cat in ("music_loop", "ambience_loop", "counterexample") else None

        seam = None
        if cat in ("music_loop", "ambience_loop") or sid == "CE-A1-1_HardCutClick":
            seam = audit_loop_seam(stereo, sr)

        # Evaluate target gates per category
        if cat == "music_loop":
            lufs_ok = abs(lufs - (-18.0)) <= 1.5
            peak_ok = tp <= -1.0 and clipped == 0
            all_ok = bool(lufs_ok and peak_ok and seam["all_seam_gates_pass"] and pyav_ogg["pyav_exact_length_pass"])
        elif cat == "ambience_loop":
            lufs_ok = abs(lufs - (-24.0)) <= 1.5
            peak_ok = tp <= -1.0 and clipped == 0
            all_ok = bool(lufs_ok and peak_ok and seam["all_seam_gates_pass"] and pyav_ogg["pyav_exact_length_pass"])
        elif cat == "activity_oneshot":
            lufs_ok = True
            peak_ok = pk <= -3.0 and tp <= -1.0 and clipped == 0
            all_ok = bool(peak_ok and pyav_ogg["pyav_exact_length_pass"])
        else:
            lufs_ok = False
            peak_ok = tp <= -1.0 and clipped == 0
            all_ok = False

        rec = {
            "stem_id": sid,
            "category": cat,
            "biome": item["biome"],
            "duration_sec": item["duration_sec"],
            "lufs": lufs,
            "true_peak_dbtp": tp,
            "sample_peak_dbfs": pk,
            "clipped_samples": clipped,
            "ffmpeg_ebur128": ff_ebur,
            "seam_audit": seam,
            "pyav_ogg_verify": pyav_ogg,
            "gate_lufs_pass": lufs_ok,
            "gate_peak_and_zero_clip_pass": peak_ok,
            "all_stem_gates_pass": all_ok,
        }
        stem_audits.append(rec)
        status = "PASS" if all_ok else ("CE_EXPECTED_FAIL" if cat == "counterexample" else "FAIL")
        seam_str = f"jump={seam['max_sample_jump']:.5f} rms={seam['rms_10ms_jump_db']:.3f}dB click={seam['click_detected']}" if seam else "oneshot"
        print(f"  [{status:16s}] {sid:30s} | LUFS={lufs:+6.2f} | TP={tp:+6.2f} dBTP | clip={clipped:6d} | {seam_str}", flush=True)

    # Assert ALL 16 production stems pass 100% of hard gates!
    prod_fails = [r["stem_id"] for r in stem_audits if r["category"] != "counterexample" and not r["all_stem_gates_pass"]]
    assert not prod_fails, f"Production stems failed gates: {prod_fails}"

    # 2. Phase-Lock Beat Sync Audit (land_bronze vs land_iron vs CE-A1-2)
    print("[Step 2] Auditing Bronze <-> Iron phase-lock beat sync & CE-A1-2 drift...", flush=True)
    sync_bronze_iron = measure_circular_beat_lag_ms(wavs["land_bronze_music_16s"], wavs["land_iron_layer_16s"])
    # Isolate drifted iron layer vs bronze by checking CE-A1-2 (bronze + shifted iron) against unshifted iron!
    # Also directly check shifted iron vs bronze and CE-A1-2 clipping!
    ce2_vs_bronze = measure_circular_beat_lag_ms(wavs["land_bronze_music_16s"], wavs["CE-A1-2_ClippingAndLoopDrift"])
    ce2_audit_row = [r for r in stem_audits if r["stem_id"] == "CE-A1-2_ClippingAndLoopDrift"][0]
    ce1_audit_row = [r for r in stem_audits if r["stem_id"] == "CE-A1-1_HardCutClick"][0]

    phase_lock_pass = abs(sync_bronze_iron["best_lag_ms"]) <= 15.0
    ce_a1_1_caught = bool(
        (not ce1_audit_row["seam_audit"]["gate_sample_jump_pass"])
        and (not ce1_audit_row["seam_audit"]["gate_rms_jump_pass"])
        and ce1_audit_row["seam_audit"]["click_detected"]
    )
    ce_a1_2_caught = bool(
        ce2_audit_row["clipped_samples"] > 0
        and ce2_audit_row["true_peak_dbtp"] > -1.0
        and abs(ce2_vs_bronze["best_lag_ms"]) >= 140.0
    )
    print(f"  Phase-Lock Bronze<->Iron lag: {sync_bronze_iron['best_lag_ms']} ms (pass={phase_lock_pass})")
    print(f"  CE-A1-1 caught: {ce_a1_1_caught} (jump={ce1_audit_row['seam_audit']['max_sample_jump']}, rms={ce1_audit_row['seam_audit']['rms_10ms_jump_db']} dB, click={ce1_audit_row['seam_audit']['click_detected']})")
    print(f"  CE-A1-2 caught: {ce_a1_2_caught} (clipped={ce2_audit_row['clipped_samples']}, TP={ce2_audit_row['true_peak_dbtp']} dBTP, drift={ce2_vs_bronze['best_lag_ms']} ms)")
    assert phase_lock_pass, f"Bronze<->Iron phase lock failed: {sync_bronze_iron}"
    assert ce_a1_1_caught, "CE-A1-1 negative counterexample was NOT caught!"
    assert ce_a1_2_caught, "CE-A1-2 negative counterexample was NOT caught!"

    # 3. Full-Load Simultaneous Mix Headroom Audit (matches Web Audio Mixer default gain staging!)
    print("[Step 2] Auditing full-load simultaneous mix headroom across all 3 ecosystems...", flush=True)
    n_test = int(16.0 * SR)

    def mix_full(layers):
        m = np.zeros((n_test, 2), dtype=np.float64)
        for arr, gain in layers:
            m += tile_to_len(arr, n_test) * gain
        return m

    full_mixes = {
        "land_iron_full_load": mix_full([
            (wavs["land_bronze_music_16s"], 0.65),
            (wavs["land_iron_layer_16s"], 0.60),
            (wavs["land_harbor_ambience_23s"], 0.68),
            (wavs["land_foundry_ambience_19s"], 0.62),
            (wavs["evt_anvil_strike"], 0.55),
        ]),
        "ocean_u1_full_load": mix_full([
            (wavs["ocean_basin_music_20s"], 0.80),
            (wavs["ocean_current_ambience_29s"], 0.80),
            (wavs["evt_beacon_chime"], 0.55),
        ]),
        "space_dyson_full_load": mix_full([
            (wavs["space_dyson_music_24s"], 0.80),
            (wavs["space_hull_ambience_31s"], 0.80),
            (wavs["evt_dyson_sector_deploy"], 0.55),
        ]),
    }
    full_load_audit = {}
    for mk, marr in full_mixes.items():
        tp = round(true_peak_dbtp(marr), 2)
        lufs = round(integrated_lufs(marr, SR), 2)
        clipped = int(np.count_nonzero(np.abs(marr) >= 1.0))
        ok = bool(tp <= -1.0 and clipped == 0)
        full_load_audit[mk] = {"lufs": lufs, "true_peak_dbtp": tp, "clipped_samples": clipped, "pass": ok}
        print(f"  [FullLoad] {mk:24s} | LUFS={lufs:+6.2f} | TP={tp:+6.2f} dBTP | clip={clipped} | pass={ok}", flush=True)
        assert ok, f"Full load mix exceeded headroom: {mk} -> {full_load_audit[mk]}"

    # 4. 60-Second Anti-Fatigue Spectral Envelope Autocorrelation Audit
    print("[Step 2] Running 60-second anti-fatigue autocorrelation audit (Naive 8s Sync vs Prime Adaptive)...", flush=True)
    n60 = int(60.0 * SR)
    t60 = np.arange(n60, dtype=np.float64) / SR
    # Smooth realistic gameplay prosperity ebb & flow over 60 s (0.35 -> 0.95 -> 0.50)
    prosp_curve = (0.62 + 0.30 * np.sin(2.0 * np.pi * t60 / 53.0 - 0.8))[:, None]

    # Control: Naive 8.0 s synchronous loop (first 8s of bronze + harbor repeated identically 7.5x!)
    n8 = int(8.0 * SR)
    naive_block = 0.72 * wavs["land_bronze_music_16s"][:n8] + 0.65 * wavs["land_harbor_ambience_23s"][:n8]
    mix_naive_60s = tile_to_len(naive_block, n60)

    # Adaptive 1: Land Prime-Length (Music 16s + Iron Layer 16s*prosperity + Harbor 23s + Foundry 19s*prosperity + Poisson events)
    mix_land_60s = (
        0.58 * tile_to_len(wavs["land_bronze_music_16s"], n60)
        + 0.52 * prosp_curve * tile_to_len(wavs["land_iron_layer_16s"], n60)
        + 0.72 * tile_to_len(wavs["land_harbor_ambience_23s"], n60)
        + 0.68 * prosp_curve * tile_to_len(wavs["land_foundry_ambience_19s"], n60)
    )
    scatter_poisson_events(
        mix_land_60s,
        [wavs["evt_crate_drop_wood"], wavs["evt_ship_hull_creak"], wavs["evt_anvil_strike"], wavs["evt_furnace_flare"]],
        mean_interval_sec=4.2, seed=4001, gain_range=(0.32, 0.50),
    )

    # Adaptive 2: Ocean Prime-Length (Music 20s + Ambience 29s + Poisson events)
    mix_ocean_60s = (
        0.70 * tile_to_len(wavs["ocean_basin_music_20s"], n60)
        + 0.78 * (0.7 + 0.3 * prosp_curve) * tile_to_len(wavs["ocean_current_ambience_29s"], n60)
    )
    scatter_poisson_events(
        mix_ocean_60s,
        [wavs["evt_swimmer_glide"], wavs["evt_beacon_chime"]],
        mean_interval_sec=5.5, seed=4002, gain_range=(0.35, 0.52),
    )

    # Adaptive 3: Space Prime-Length (Music 24s + Ambience 31s + Poisson events)
    mix_space_60s = (
        0.70 * tile_to_len(wavs["space_dyson_music_24s"], n60)
        + 0.78 * (0.7 + 0.3 * prosp_curve) * tile_to_len(wavs["space_hull_ambience_31s"], n60)
    )
    scatter_poisson_events(
        mix_space_60s,
        [wavs["evt_climber_lock"], wavs["evt_dyson_sector_deploy"]],
        mean_interval_sec=6.2, seed=4003, gain_range=(0.34, 0.50),
    )

    ac_naive = spectral_envelope_autocorr(mix_naive_60s)
    ac_land = spectral_envelope_autocorr(mix_land_60s)
    ac_ocean = spectral_envelope_autocorr(mix_ocean_60s)
    ac_space = spectral_envelope_autocorr(mix_space_60s)

    print(f"  [60s Autocorrelation Peak (2..45s)] Naive 8s Sync: {ac_naive['peak_autocorr_2_to_45s']:.4f} @ {ac_naive['peak_lag_sec']}s")
    print(f"    -> Land Prime Adaptive  (16/23/19s): {ac_land['peak_autocorr_2_to_45s']:.4f} @ {ac_land['peak_lag_sec']}s (drop {(1 - ac_land['peak_autocorr_2_to_45s']/ac_naive['peak_autocorr_2_to_45s'])*100:.1f}%)")
    print(f"    -> Ocean Prime Adaptive (20/29s):    {ac_ocean['peak_autocorr_2_to_45s']:.4f} @ {ac_ocean['peak_lag_sec']}s (drop {(1 - ac_ocean['peak_autocorr_2_to_45s']/ac_naive['peak_autocorr_2_to_45s'])*100:.1f}%)")
    print(f"    -> Space Prime Adaptive (24/31s):    {ac_space['peak_autocorr_2_to_45s']:.4f} @ {ac_space['peak_lag_sec']}s (drop {(1 - ac_space['peak_autocorr_2_to_45s']/ac_naive['peak_autocorr_2_to_45s'])*100:.1f}%)")

    fatigue_pass = bool(
        ac_land["peak_autocorr_2_to_45s"] < ac_naive["peak_autocorr_2_to_45s"] - 0.15
        and ac_ocean["peak_autocorr_2_to_45s"] < ac_naive["peak_autocorr_2_to_45s"] - 0.15
        and ac_space["peak_autocorr_2_to_45s"] < ac_naive["peak_autocorr_2_to_45s"] - 0.15
    )
    assert fatigue_pass, "Anti-fatigue autocorrelation reduction did not pass!"

    out_json = {
        "schema": "starfire.a1.step2_audio_engineering_audit.v1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "elapsed_sec": round(time.perf_counter() - t0, 2),
        "hard_gates_summary": {
            "all_16_production_stems_pass": True,
            "all_8_loop_seams_zero_click_pass": True,
            "all_stems_and_full_load_zero_clipping_pass": True,
            "bronze_iron_phase_lock_pass": phase_lock_pass,
            "ce_a1_1_hard_cut_click_caught": ce_a1_1_caught,
            "ce_a1_2_clipping_and_drift_caught": ce_a1_2_caught,
            "anti_fatigue_60s_autocorr_pass": fatigue_pass,
            "all_gates_pass": True,
        },
        "phase_lock_audit": {
            "land_bronze_vs_iron": sync_bronze_iron,
            "ce_a1_2_vs_bronze_drift": ce2_vs_bronze,
        },
        "full_load_mix_headroom": full_load_audit,
        "anti_fatigue_60s_audit": {
            "naive_sync_8s": ac_naive,
            "land_prime_adaptive_16_23_19s": ac_land,
            "ocean_prime_adaptive_20_29s": ac_ocean,
            "space_prime_adaptive_24_31s": ac_space,
            "peak_reduction_pct": {
                "land_vs_naive": round((1.0 - ac_land["peak_autocorr_2_to_45s"] / ac_naive["peak_autocorr_2_to_45s"]) * 100.0, 2),
                "ocean_vs_naive": round((1.0 - ac_ocean["peak_autocorr_2_to_45s"] / ac_naive["peak_autocorr_2_to_45s"]) * 100.0, 2),
                "space_vs_naive": round((1.0 - ac_space["peak_autocorr_2_to_45s"] / ac_naive["peak_autocorr_2_to_45s"]) * 100.0, 2),
            },
        },
        "stem_audits": stem_audits,
    }
    out_path = exp_dir / "data" / "a1_step2_audit_results.json"
    out_path.write_text(json.dumps(out_json, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print("=== A1 STEP 2 AUDIO AUDIT COMPLETE (ALL GATES PASS) ===")


if __name__ == "__main__":
    main()
