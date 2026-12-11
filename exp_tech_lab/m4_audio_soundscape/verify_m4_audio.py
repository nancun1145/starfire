#!/usr/bin/env python3
"""
Starfire Tech Frontier Lab — Module 4 Automated Acoustic Verification & Board Generator

Run with:
  /opt/pyenv/shims/python3 exp_tech_lab/m4_audio_soundscape/verify_m4_audio.py

Stage 1 (Playwright in pyenv Python):
  - Checks soundscape_engine.js byte size < 30 KB
  - Loads m4_test.html over local HTTP in headless Chromium
  - Verifies autoplay-safe muted start, live gesture unlock, controls, 0 console/page errors
  - Executes OfflineAudioContext suite to capture deterministic stereo Float32 PCM buffers
Stage 2 (NumPy + PIL in /usr/bin/python3 --analyze):
  - Performs Welch PSD, spectral centroid, band energy, modulation depth, STFT, and
    physical speed-of-sound thunder delay verification
  - Writes exp_tech_lab/m4_audio_soundscape/m4_metrics.json
  - Plots publication-grade verification board to exp_tech_lab/boards/m4_audio_spectrogram.png
"""

import base64
import functools
import http.server
import json
import math
import os
import socketserver
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent
BOARD_PATH = ROOT_DIR.parent / "boards" / "m4_audio_spectrogram.png"
ENGINE_PATH = ROOT_DIR / "soundscape_engine.js"
METRICS_PATH = ROOT_DIR / "m4_metrics.json"
BUDGET_BYTES = 30 * 1024  # 30 KB strict ceiling (30,720 bytes)
SPEED_OF_SOUND = 343.0


# =============================================================================
# Stage 1: Playwright Headless Chromium Capture
# =============================================================================

class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format, *args):
        pass


def start_local_server(directory: Path):
    handler = functools.partial(QuietHandler, directory=str(directory))
    server = socketserver.TCPServer(("127.0.0.1", 0), handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, port


def run_browser_capture():
    from playwright.sync_api import sync_playwright

    engine_bytes = ENGINE_PATH.stat().st_size
    print(f"[M4] soundscape_engine.js size: {engine_bytes:,} bytes ({engine_bytes / 1024:.2f} KB / 30.00 KB budget)")

    server, port = start_local_server(ROOT_DIR)
    url = f"http://127.0.0.1:{port}/m4_test.html"
    console_errors = []
    console_warnings = []
    page_errors = []

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(
                headless=True,
                args=[
                    "--no-sandbox",
                    "--use-fake-ui-for-media-stream",
                    "--mute-audio",
                ],
            )
            context = browser.new_context()
            page = context.new_page()

            def on_console(msg):
                t = msg.type
                txt = msg.text
                if t == "error":
                    console_errors.append(txt)
                elif t == "warning":
                    console_warnings.append(txt)

            page.on("console", on_console)
            page.on("pageerror", lambda err: page_errors.append(str(err)))

            page.goto(url, wait_until="networkidle")
            page.wait_for_timeout(180)

            # 1) Verify autoplay-safe initial muted / uninitialized live state
            initial_state = page.evaluate("() => window.__m4LiveEngine.getState()")
            initial_analyser = page.evaluate("""() => {
                const d = window.__m4LiveEngine.getAnalyserData();
                return { binCount: d.binCount, rms: d.rms, peak: d.peak };
            }""")

            # 2) Real user gesture click to unlock & unmute live AudioContext
            page.click("#btnMute")
            page.wait_for_timeout(200)
            unlocked_state = page.evaluate("() => window.__m4LiveEngine.getState()")

            # Exercise live API controls
            live_exercise = page.evaluate("""async () => {
                const eng = window.__m4LiveEngine;
                eng.setMasterVolume(0.75);
                eng.setLayer('L2');
                eng.setWeather('thunderstorm');
                const lt = eng.triggerLightning(515, -0.5);
                const horn = eng.playRaidHorn();
                const chime = eng.playWonderChime();
                await new Promise(r => setTimeout(r, 140));
                const metrics = eng.getMetrics();
                const analyser = eng.getAnalyserData();
                eng.setMuted(true);
                const mutedAfter = eng.getState();
                eng.destroy();
                const afterDestroy = eng.getState();
                return {
                    lt, horn, chime, metrics,
                    analyserRms: analyser.rms,
                    analyserPeak: analyser.peak,
                    analyserBins: analyser.binCount,
                    mutedAfter, afterDestroy
                };
            }""")

            # 3) Run full deterministic OfflineAudioContext suite inside Chromium
            print("[M4] Running OfflineAudioContext render suite (12 scenarios) in Chromium...")
            offline_results = page.evaluate("() => window.runM4OfflineSuite()")
            print(f"[M4] Rendered {len(offline_results)} offline scenarios successfully.")

            browser.close()
    finally:
        server.shutdown()
        server.server_close()

    capture = {
        "engine_bytes": engine_bytes,
        "engine_kb": round(engine_bytes / 1024.0, 2),
        "budget_bytes": BUDGET_BYTES,
        "console_errors": console_errors,
        "console_warnings": console_warnings,
        "page_errors": page_errors,
        "live": {
            "initial_state": initial_state,
            "initial_analyser": initial_analyser,
            "unlocked_state": unlocked_state,
            "exercise": live_exercise,
        },
        "offline": offline_results,
    }

    with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as tf:
        json.dump(capture, tf)
        raw_path = tf.name

    try:
        cmd = ["/usr/bin/python3", str(Path(__file__).resolve()), "--analyze", raw_path]
        res = subprocess.run(cmd, check=False)
        if res.returncode != 0:
            sys.exit(res.returncode)
    finally:
        if os.path.exists(raw_path):
            os.unlink(raw_path)


# =============================================================================
# Stage 2: Scientific NumPy Acoustic Analysis & PIL Verification Board
# =============================================================================

def decode_stereo(entry):
    import numpy as np
    left = np.frombuffer(base64.b64decode(entry["leftB64"]), dtype=np.float32).copy()
    right = np.frombuffer(base64.b64decode(entry["rightB64"]), dtype=np.float32).copy()
    mono = 0.5 * (left + right)
    return left, right, mono, int(entry["sampleRate"])


def welch_psd(sig, sr, nfft=4096):
    import numpy as np
    hop = nfft // 2
    win = np.hanning(nfft).astype(np.float64)
    win_norm = np.sum(win ** 2)
    if len(sig) < nfft:
        padded = np.zeros(nfft, dtype=np.float64)
        padded[: len(sig)] = sig
        frames = [padded]
    else:
        frames = [sig[i : i + nfft] for i in range(0, len(sig) - nfft + 1, hop)]
    acc = np.zeros(nfft // 2 + 1, dtype=np.float64)
    for fr in frames:
        spec = np.fft.rfft(fr.astype(np.float64) * win)
        acc += (np.abs(spec) ** 2) / win_norm
    psd = acc / max(1, len(frames))
    freqs = np.fft.rfftfreq(nfft, 1.0 / sr)
    return freqs, psd


def band_energies(freqs, psd):
    import numpy as np
    bands = {
        "sub": (20.0, 120.0),
        "low": (120.0, 500.0),
        "mid": (500.0, 2000.0),
        "high": (2000.0, 12000.0),
    }
    df = freqs[1] - freqs[0]
    out_rms = {}
    out_db = {}
    total_e = float(np.sum(psd[(freqs >= 20.0) & (freqs <= 12000.0)]) * df) + 1e-18
    out_share = {}
    for name, (f0, f1) in bands.items():
        mask = (freqs >= f0) & (freqs < f1)
        # Parseval-scaled band RMS estimate
        e = float(np.sum(psd[mask]) * df)
        rms = math.sqrt(max(0.0, e) * 2.0 / max(1.0, freqs[-1] * 2.0) * len(freqs))
        # Direct normalized RMS from PSD power sum:
        # Since win_norm = sum(w^2), mean(x^2) ~= (2/Nfft) * sum(psd)
        power = float(np.sum(psd[mask]) * 2.0 / ((len(freqs) - 1) * 2))
        b_rms = math.sqrt(max(1e-14, power))
        out_rms[name] = round(b_rms, 6)
        out_db[name] = round(20.0 * math.log10(max(1e-7, b_rms)), 2)
        out_share[name] = round(e / total_e, 4)
    return out_rms, out_db, out_share


def spectral_centroid(freqs, psd, f_lo=25.0, f_hi=12000.0):
    import numpy as np
    mask = (freqs >= f_lo) & (freqs <= f_hi)
    mag = np.sqrt(np.maximum(psd[mask], 0.0))
    denom = float(np.sum(mag)) + 1e-15
    return float(np.sum(freqs[mask] * mag) / denom)


def modulation_index(mono, sr, win_ms=50.0, hop_ms=10.0):
    import numpy as np
    w = max(16, int(sr * win_ms / 1000.0))
    h = max(8, int(sr * hop_ms / 1000.0))
    # Skip initial 0.25s startup transient
    start = int(sr * 0.25)
    seg = mono[start:] if len(mono) > start + w else mono
    vals = []
    for i in range(0, len(seg) - w, h):
        vals.append(math.sqrt(float(np.mean(seg[i : i + w] ** 2))))
    arr = np.array(vals, dtype=np.float64)
    mean = float(np.mean(arr)) + 1e-12
    return float(np.std(arr) / mean)


def stereo_correlation(left, right):
    import numpy as np
    l = left - np.mean(left)
    r = right - np.mean(right)
    denom = math.sqrt(float(np.sum(l * l) * np.sum(r * r))) + 1e-15
    return float(np.sum(l * r) / denom)


def compute_stft_db(sig, sr, nfft=2048, hop=256, max_hz=4500.0):
    import numpy as np
    win = np.hanning(nfft).astype(np.float64)
    n_frames = max(1, 1 + (len(sig) - nfft) // hop)
    freqs = np.fft.rfftfreq(nfft, 1.0 / sr)
    max_bin = int(np.searchsorted(freqs, max_hz))
    spec = np.zeros((max_bin, n_frames), dtype=np.float64)
    for k in range(n_frames):
        fr = sig[k * hop : k * hop + nfft]
        if len(fr) < nfft:
            tmp = np.zeros(nfft, dtype=np.float64)
            tmp[: len(fr)] = fr
            fr = tmp
        mag = np.abs(np.fft.rfft(fr * win))[:max_bin] / (nfft * 0.25)
        spec[:, k] = 20.0 * np.log10(np.maximum(mag, 1e-6))
    return freqs[:max_bin], spec


def rms_envelope(sig, sr, win_ms=12.0, hop_ms=2.0):
    import numpy as np
    w = max(16, int(sr * win_ms / 1000.0))
    h = max(8, int(sr * hop_ms / 1000.0))
    n = max(1, (len(sig) - w) // h)
    t = np.arange(n, dtype=np.float64) * (h / sr)
    sq = sig.astype(np.float64) ** 2
    cs = np.concatenate([[0.0], np.cumsum(sq)])
    idx = np.arange(n) * h
    env = np.sqrt(np.maximum(0.0, (cs[idx + w] - cs[idx]) / w))
    return t, env


def find_spectral_peaks(freqs, psd, top_k=6, min_hz=50.0, max_hz=4500.0, sep_hz=35.0):
    import numpy as np
    mask = (freqs >= min_hz) & (freqs <= max_hz)
    f_sub = freqs[mask]
    p_sub = 10.0 * np.log10(np.maximum(psd[mask], 1e-18))
    order = np.argsort(p_sub)[::-1]
    peaks = []
    for idx in order:
        f = float(f_sub[idx])
        db = float(p_sub[idx])
        if all(abs(f - pf) >= sep_hz for pf, _ in peaks):
            peaks.append((round(f, 1), round(db, 2)))
            if len(peaks) >= top_k:
                break
    return peaks


def analyze_and_plot(raw_path: str):
    import numpy as np
    from PIL import Image, ImageDraw, ImageFont

    with open(raw_path, "r") as f:
        cap = json.load(f)

    offline = cap["offline"]
    checks = []

    def add_check(name, passed, detail):
        checks.append({"name": name, "passed": bool(passed), "detail": detail})
        status = "PASS" if passed else "FAIL"
        print(f"  [{status}] {name}: {detail}")

    print("\n[M4] === Quantitative Acoustic Verification ===")

    # --- 0. Size budget & Live Autoplay Safety ---
    eb = cap["engine_bytes"]
    add_check("script_size_under_30kb", eb < BUDGET_BYTES, f"{eb:,} B ({eb/1024:.2f} KB < 30.00 KB)")
    add_check(
        "zero_console_and_page_errors",
        len(cap["console_errors"]) == 0 and len(cap["console_warnings"]) == 0 and len(cap["page_errors"]) == 0,
        f"errors={len(cap['console_errors'])}, warnings={len(cap['console_warnings'])}, page_errors={len(cap['page_errors'])}",
    )
    init_st = cap["live"]["initial_state"]
    unl_st = cap["live"]["unlocked_state"]
    add_check(
        "autoplay_safe_muted_start",
        init_st["muted"] is True and init_st["unlocked"] is False and init_st["contextState"] == "uninitialized",
        f"initial={init_st['contextState']}, muted={init_st['muted']}",
    )
    add_check(
        "live_gesture_unlock_running",
        unl_st["unlocked"] is True and unl_st["muted"] is False and unl_st["contextState"] == "running" and unl_st["activeVoices"] > 0,
        f"state={unl_st['contextState']}, muted={unl_st['muted']}, voices={unl_st['activeVoices']}",
    )

    # --- 1. L1 / L2 / L3 Layer Analysis ---
    layer_stats = {}
    layer_psd = {}
    for layer in ("L1", "L2", "L3"):
        sc = offline[f"layer_{layer}"]
        l, r, m, sr = decode_stereo(sc)
        # Skip first 0.2s for steady-state spectrum
        freqs, psd = welch_psd(m[int(sr * 0.2):], sr, 4096)
        b_rms, b_db, b_share = band_energies(freqs, psd)
        centroid = spectral_centroid(freqs, psd)
        mod_idx = modulation_index(m, sr)
        corr = stereo_correlation(l, r)
        layer_psd[layer] = (freqs, psd)
        layer_stats[layer] = {
            "rms": round(float(sc["rms"]), 5),
            "peak": round(float(sc["peak"]), 5),
            "centroid_hz": round(centroid, 1),
            "mod_index": round(mod_idx, 4),
            "stereo_corr": round(corr, 4),
            "band_rms": b_rms,
            "band_db": b_db,
            "band_share": b_share,
            "anvilCount": sc["metrics"]["anvilCount"],
            "birdCount": sc["metrics"]["birdCount"],
            "creakCount": sc["metrics"]["creakCount"],
        }

    c1 = layer_stats["L1"]["centroid_hz"]
    c2 = layer_stats["L2"]["centroid_hz"]
    c3 = layer_stats["L3"]["centroid_hz"]
    add_check(
        "layers_non_zero_no_clip",
        all(0.015 < layer_stats[k]["rms"] < 0.7 and layer_stats[k]["peak"] <= 0.99 for k in ("L1", "L2", "L3")),
        f"RMS L1={layer_stats['L1']['rms']:.4f}, L2={layer_stats['L2']['rms']:.4f}, L3={layer_stats['L3']['rms']:.4f}",
    )
    add_check(
        "layers_distinct_spectral_centroids",
        c1 < c3 < c2 and (c2 - c1) > 450.0,
        f"L1={c1:.1f} Hz < L3={c3:.1f} Hz < L2={c2:.1f} Hz",
    )
    add_check(
        "L1_strongest_sub_bass_share",
        layer_stats["L1"]["band_share"]["sub"] > layer_stats["L2"]["band_share"]["sub"] * 5.0
        and layer_stats["L1"]["band_share"]["sub"] > layer_stats["L3"]["band_share"]["sub"] * 2.5,
        f"Sub share: L1={layer_stats['L1']['band_share']['sub']*100:.1f}%, L2={layer_stats['L2']['band_share']['sub']*100:.1f}%, L3={layer_stats['L3']['band_share']['sub']*100:.1f}%",
    )
    add_check(
        "L3_rhythmic_water_lapping_modulation",
        layer_stats["L3"]["mod_index"] > layer_stats["L1"]["mod_index"] * 1.4,
        f"ModIndex: L3={layer_stats['L3']['mod_index']:.3f} vs L1={layer_stats['L1']['mod_index']:.3f}, L2={layer_stats['L2']['mod_index']:.3f}",
    )
    add_check(
        "L2_procedural_anvil_and_birds_active",
        layer_stats["L2"]["anvilCount"] >= 2 and layer_stats["L2"]["birdCount"] >= 2 and layer_stats["L3"]["creakCount"] >= 2,
        f"L2 anvils={layer_stats['L2']['anvilCount']}, birds={layer_stats['L2']['birdCount']}; L3 creaks={layer_stats['L3']['creakCount']}",
    )

    # --- 2. 4 Weather Modes Analysis ---
    weather_stats = {}
    for w in ("clear", "drizzle", "thunderstorm", "blizzard"):
        sc = offline[f"weather_{w}"]
        l, r, m, sr = decode_stereo(sc)
        freqs, psd = welch_psd(m[int(sr * 0.2):], sr, 4096)
        b_rms, b_db, b_share = band_energies(freqs, psd)
        weather_stats[w] = {
            "rms": round(float(sc["rms"]), 5),
            "peak": round(float(sc["peak"]), 5),
            "centroid_hz": round(spectral_centroid(freqs, psd), 1),
            "band_rms": b_rms,
            "band_db": b_db,
            "band_share": b_share,
        }

    l2_bliz_birds = offline["weather_L2_blizzard"]["metrics"]["birdCount"]
    add_check(
        "weather_drizzle_high_band_boost",
        weather_stats["drizzle"]["band_rms"]["high"] > weather_stats["clear"]["band_rms"]["high"] * 2.5,
        f"High RMS: drizzle={weather_stats['drizzle']['band_rms']['high']:.4f} vs clear={weather_stats['clear']['band_rms']['high']:.4f}",
    )
    add_check(
        "weather_thunderstorm_broadband_and_sub_surge",
        weather_stats["thunderstorm"]["band_rms"]["sub"] > weather_stats["clear"]["band_rms"]["sub"] * 1.2
        and weather_stats["thunderstorm"]["rms"] > weather_stats["clear"]["rms"] * 1.35,
        f"Storm RMS={weather_stats['thunderstorm']['rms']:.4f} (sub={weather_stats['thunderstorm']['band_rms']['sub']:.4f}) vs Clear RMS={weather_stats['clear']['rms']:.4f} (sub={weather_stats['clear']['band_rms']['sub']:.4f})",
    )
    add_check(
        "weather_blizzard_mid_howl_high_gusts_birds_suppressed",
        weather_stats["blizzard"]["band_rms"]["mid"] > weather_stats["clear"]["band_rms"]["mid"] * 1.8
        and weather_stats["blizzard"]["band_rms"]["high"] > weather_stats["clear"]["band_rms"]["high"] * 2.5
        and l2_bliz_birds == 0,
        f"Blizzard mid={weather_stats['blizzard']['band_rms']['mid']:.4f}, high={weather_stats['blizzard']['band_rms']['high']:.4f}, L2_blizzard_birds={l2_bliz_birds}",
    )

    # --- 3. Lightning-to-Thunder Physical Speed-of-Sound Delay ---
    lt_sc = offline["thunder_515m"]
    lt_l, lt_r, lt_m, lt_sr = decode_stereo(lt_sc)
    expected_delay = 515.0 / SPEED_OF_SOUND  # 1.5014577 s
    t_env, env_l = rms_envelope(lt_l, lt_sr, win_ms=10.0, hop_ms=2.0)
    _, env_r = rms_envelope(lt_r, lt_sr, win_ms=10.0, hop_ms=2.0)
    _, env_m = rms_envelope(lt_m, lt_sr, win_ms=10.0, hop_ms=2.0)
    env_max_lr = np.maximum(env_l, env_r)

    # Measure flash cue [0, 0.04s], quiet propagation gap [0.06, 1.45s], and thunder onset (>0.06s)
    flash_peak = float(np.max(np.abs(lt_m[: int(lt_sr * 0.04)])))
    gap_rms = float(np.sqrt(np.mean(lt_m[int(lt_sr * 0.06) : int(lt_sr * 1.45)] ** 2)))

    post_mask = t_env >= 0.06
    post_t = t_env[post_mask]
    post_env = env_max_lr[post_mask]
    global_env_peak = float(np.max(post_env))
    # Leading-edge onset: first frame reaching 15% of peak thunder envelope
    onset_idx = int(np.argmax(post_env >= 0.15 * global_env_peak))
    measured_onset_sec = float(post_t[onset_idx])
    # Initial crack peak time in [0.06s, 2.0s]
    crack_mask = (t_env >= 0.06) & (t_env <= 2.0)
    peak_onset_sec = float(t_env[crack_mask][int(np.argmax(env_max_lr[crack_mask]))])
    onset_err_sec = abs(measured_onset_sec - expected_delay)
    peak_err_sec = abs(peak_onset_sec - expected_delay)

    # Stereo rolling canyon echo check: initial crack (pan=-0.55 => L>R) vs Echo 1 (~1.92-2.32s => R>L)
    def win_rms(sig, t0, t1):
        a, b = int(t0 * lt_sr), int(t1 * lt_sr)
        return float(np.sqrt(np.mean(sig[a:b] ** 2)))

    crack_l_rms, crack_r_rms = win_rms(lt_l, 1.50, 1.85), win_rms(lt_r, 1.50, 1.85)
    echo1_l_rms, echo1_r_rms = win_rms(lt_l, 1.94, 2.34), win_rms(lt_r, 1.94, 2.34)
    echo2_l_rms, echo2_r_rms = win_rms(lt_l, 2.45, 2.90), win_rms(lt_r, 2.45, 2.90)

    thunder_stats = {
        "distance_m": 515.0,
        "expected_delay_sec": round(expected_delay, 4),
        "returned_delay_sec": round(float(lt_sc["eventResult"]["delaySec"]), 4),
        "measured_onset_sec": round(measured_onset_sec, 4),
        "measured_peak_sec": round(peak_onset_sec, 4),
        "onset_error_sec": round(onset_err_sec, 4),
        "peak_error_sec": round(peak_err_sec, 4),
        "flash_cue_peak": round(flash_peak, 5),
        "propagation_gap_rms": round(gap_rms, 6),
        "peak": round(float(lt_sc["peak"]), 5),
        "crack_lr_rms": [round(crack_l_rms, 4), round(crack_r_rms, 4)],
        "echo1_lr_rms": [round(echo1_l_rms, 4), round(echo1_r_rms, 4)],
        "echo2_lr_rms": [round(echo2_l_rms, 4), round(echo2_r_rms, 4)],
    }
    add_check(
        "thunder_physical_delay_accuracy",
        onset_err_sec < 0.08 and peak_err_sec < 0.08 and gap_rms < 1e-4,
        f"expected={expected_delay:.3f}s, onset={measured_onset_sec:.3f}s (err={onset_err_sec:.3f}s), peak={peak_onset_sec:.3f}s (err={peak_err_sec:.3f}s), gapRMS={gap_rms:.6f}",
    )
    add_check(
        "thunder_stereo_rolling_echoes_and_headroom",
        crack_l_rms > crack_r_rms and echo1_r_rms > echo1_l_rms and lt_sc["peak"] <= 0.99,
        f"Crack L/R={crack_l_rms:.3f}/{crack_r_rms:.3f} -> Echo1 L/R={echo1_l_rms:.3f}/{echo1_r_rms:.3f}, peak={lt_sc['peak']:.3f}",
    )

    # --- 4. Raid Horn & Wonder Chime Stingers ---
    horn_sc = offline["stinger_horn"]
    h_l, h_r, h_m, h_sr = decode_stereo(horn_sc)
    h_freqs, h_psd = welch_psd(h_m[int(h_sr * 0.25) : int(h_sr * 2.1)], h_sr, 8192)
    h_peaks = find_spectral_peaks(h_freqs, h_psd, top_k=6, min_hz=60.0, max_hz=1500.0, sep_hz=55.0)
    h_body_rms = float(np.sqrt(np.mean(h_m[int(h_sr * 0.25) : int(h_sr * 1.8)] ** 2)))
    h_tail_rms = float(np.sqrt(np.mean(h_m[int(h_sr * 4.1) :] ** 2)))
    horn_has_f0 = any(82.0 <= f <= 104.0 for f, _ in h_peaks)
    horn_has_harm = any(170.0 <= f <= 490.0 for f, _ in h_peaks)

    chime_sc = offline["stinger_chime"]
    c_l, c_r, c_m, c_sr = decode_stereo(chime_sc)
    c_freqs, c_psd = welch_psd(c_m[int(c_sr * 0.1) : int(c_sr * 3.2)], c_sr, 8192)
    c_peaks = find_spectral_peaks(c_freqs, c_psd, top_k=7, min_hz=120.0, max_hz=2600.0, sep_hz=55.0)
    c_body_rms = float(np.sqrt(np.mean(c_m[int(c_sr * 0.2) : int(c_sr * 2.2)] ** 2)))
    c_tail_rms = float(np.sqrt(np.mean(c_m[int(c_sr * 4.8) :] ** 2)))
    chime_has_bell = any(275.0 <= f <= 315.0 for f, _ in c_peaks) or any(420.0 <= f <= 460.0 for f, _ in c_peaks)

    stinger_stats = {
        "raid_horn": {
            "rms": round(float(horn_sc["rms"]), 5),
            "peak": round(float(horn_sc["peak"]), 5),
            "body_rms": round(h_body_rms, 5),
            "tail_rms": round(h_tail_rms, 5),
            "decay_ratio": round(h_tail_rms / max(1e-9, h_body_rms), 4),
            "top_peaks_hz_db": h_peaks,
        },
        "wonder_chime": {
            "rms": round(float(chime_sc["rms"]), 5),
            "peak": round(float(chime_sc["peak"]), 5),
            "body_rms": round(c_body_rms, 5),
            "tail_rms": round(c_tail_rms, 5),
            "decay_ratio": round(c_tail_rms / max(1e-9, c_body_rms), 4),
            "top_peaks_hz_db": c_peaks,
        },
    }
    add_check(
        "raid_horn_harmonics_decay_no_clip",
        horn_has_f0 and horn_has_harm and h_tail_rms < h_body_rms * 0.12 and horn_sc["peak"] <= 0.99,
        f"peak={horn_sc['peak']:.3f}, decayRatio={h_tail_rms/max(1e-9,h_body_rms):.3f}, topHz={[f for f,_ in h_peaks[:4]]}",
    )
    add_check(
        "wonder_chime_harmonics_decay_no_clip",
        chime_has_bell and c_tail_rms < c_body_rms * 0.15 and chime_sc["peak"] <= 0.99,
        f"peak={chime_sc['peak']:.3f}, decayRatio={c_tail_rms/max(1e-9,c_body_rms):.3f}, topHz={[f for f,_ in c_peaks[:5]]}",
    )

    # --- 5. Crossfade Stability Check ---
    xf_sc = offline["xfade_L1_L2"]
    _, _, xf_m, xf_sr = decode_stereo(xf_sc)
    max_step_jump = float(np.max(np.abs(np.diff(xf_m[int(xf_sr * 0.05) :]))))
    add_check(
        "smooth_layer_crossfade_no_clicks",
        xf_sc["peak"] <= 0.99 and max_step_jump < 0.25,
        f"peak={xf_sc['peak']:.3f}, maxSampleDelta={max_step_jump:.4f}",
    )

    all_passed = all(c["passed"] for c in checks)

    metrics_out = {
        "module": "M4_Pure_Procedural_WebAudio_Spatial_Soundscape",
        "all_passed": all_passed,
        "engine_file": str(ENGINE_PATH),
        "engine_bytes": eb,
        "engine_kb": round(eb / 1024.0, 2),
        "budget_kb": 30.0,
        "console_errors": cap["console_errors"],
        "console_warnings": cap["console_warnings"],
        "page_errors": cap["page_errors"],
        "live_browser_check": {
            "initial_state": init_st,
            "unlocked_state": unl_st,
            "after_destroy": cap["live"]["exercise"]["afterDestroy"],
        },
        "layers": layer_stats,
        "weathers": weather_stats,
        "weather_L2_blizzard_birdCount": l2_bliz_birds,
        "thunder_515m": thunder_stats,
        "stingers": stinger_stats,
        "checks": checks,
    }
    METRICS_PATH.write_text(json.dumps(metrics_out, indent=2))
    print(f"\n[M4] Saved quantitative metrics -> {METRICS_PATH}")

    # =========================================================================
    # Plot Publication-Grade 4-Panel Verification Board (PIL + NumPy)
    # =========================================================================
    BOARD_PATH.parent.mkdir(parents=True, exist_ok=True)
    render_board(
        BOARD_PATH,
        metrics_out,
        layer_psd,
        (t_env, env_l, env_r, lt_l, lt_r, lt_sr),
        (h_m, h_sr),
        (c_m, c_sr),
    )
    print(f"[M4] Saved spectrogram verification board -> {BOARD_PATH}")

    if not all_passed:
        print("[M4] ERROR: One or more acoustic verification checks FAILED!")
        sys.exit(1)
    print(f"[M4] ALL {len(checks)}/{len(checks)} CHECKS PASSED!")


def load_font(size, bold=False, mono=False):
    from PIL import ImageFont
    candidates = []
    if mono:
        candidates = [
            "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationMono-Bold.ttf" if bold else "/usr/share/fonts/truetype/liberation/LiberationMono-Regular.ttf",
        ]
    else:
        candidates = [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        ]
    for p in candidates:
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def magma_lut():
    """256x3 smooth dark-to-gold/white scientific spectrogram colormap."""
    import numpy as np
    stops = np.array([
        [0.00,   9,  12,  22],
        [0.20,  28,  20,  66],
        [0.42,  98,  34, 114],
        [0.64, 188,  62,  92],
        [0.82, 240, 142,  58],
        [1.00, 253, 236, 152],
    ], dtype=np.float64)
    x = np.linspace(0.0, 1.0, 256)
    lut = np.zeros((256, 3), dtype=np.uint8)
    for c in range(3):
        lut[:, c] = np.clip(np.interp(x, stops[:, 0], stops[:, c + 1]), 0, 255).astype(np.uint8)
    return lut


def render_board(out_path, metrics, layer_psd, thunder_pack, horn_pack, chime_pack):
    import numpy as np
    from PIL import Image, ImageDraw

    W, H = 1920, 1180
    BG = (11, 15, 24)
    CARD = (18, 24, 37)
    BORDER = (38, 52, 76)
    GRID = (30, 41, 60)
    TXT = (232, 238, 248)
    MUTED = (142, 158, 184)
    GOLD = (242, 182, 78)
    CYAN = (76, 201, 240)
    EMERALD = (68, 214, 146)
    CORAL = (244, 106, 116)
    VIOLET = (176, 132, 246)

    img = Image.new("RGB", (W, H), BG)
    draw = ImageDraw.Draw(img)

    f_h1 = load_font(26, bold=True)
    f_h2 = load_font(18, bold=True)
    f_sub = load_font(14, bold=False)
    f_sm = load_font(12, bold=False)
    f_smb = load_font(12, bold=True)
    f_mono = load_font(13, bold=True, mono=True)
    f_mono_sm = load_font(11, bold=False, mono=True)

    # ---------------- Header Banner ----------------
    draw.rectangle([0, 0, W, 86], fill=(15, 20, 32))
    draw.line([0, 86, W, 86], fill=BORDER, width=2)
    draw.text((28, 16), "STARFIRE TECH FRONTIER LAB · MODULE 4 VERIFICATION BOARD", fill=GOLD, font=f_h1)
    draw.text(
        (28, 50),
        "Pure Procedural Web Audio API Spatial Layered Soundscape  |  OfflineAudioContext Chromium PCM -> NumPy Spectral & Delay Verification",
        fill=MUTED,
        font=f_sub,
    )

    # Size Budget & Status Badges (top-right)
    eb_kb = metrics["engine_kb"]
    passed_cnt = sum(1 for c in metrics["checks"] if c["passed"])
    total_cnt = len(metrics["checks"])
    badge_ok = metrics["all_passed"]
    size_col = EMERALD if eb_kb < 30.0 else CORAL

    # Badge 1: Size Budget
    b1 = [W - 575, 20, W - 295, 66]
    draw.rounded_rectangle(b1, radius=8, fill=(14, 34, 30), outline=size_col, width=2)
    draw.text((b1[0] + 14, b1[1] + 7), f"SIZE: {eb_kb:.2f} KB / 30 KB BUDGET", fill=size_col, font=f_mono)
    draw.text((b1[0] + 14, b1[1] + 26), f"{metrics['engine_bytes']:,} bytes · 0 external audio files", fill=MUTED, font=f_mono_sm)

    # Badge 2: Verification Pass Pill
    b2 = [W - 280, 20, W - 28, 66]
    pill_col = EMERALD if badge_ok else CORAL
    draw.rounded_rectangle(b2, radius=8, fill=(14, 36, 30) if badge_ok else (48, 18, 22), outline=pill_col, width=2)
    draw.text((b2[0] + 16, b2[1] + 7), f"ACOUSTIC CHECKS: {passed_cnt}/{total_cnt} PASS", fill=pill_col, font=f_mono)
    draw.text((b2[0] + 16, b2[1] + 26), "0 console warnings · autoplay safe", fill=MUTED, font=f_mono_sm)

    # Layout 2x2 Cards
    PAD = 22
    TOP = 106
    COL_W = (W - PAD * 3) // 2
    ROW_H = (H - TOP - PAD * 2 - 28) // 2

    p1 = (PAD, TOP, PAD + COL_W, TOP + ROW_H)
    p2 = (PAD * 2 + COL_W, TOP, W - PAD, TOP + ROW_H)
    p3 = (PAD, TOP + ROW_H + PAD, PAD + COL_W, TOP + ROW_H * 2 + PAD)
    p4 = (PAD * 2 + COL_W, TOP + ROW_H + PAD, W - PAD, TOP + ROW_H * 2 + PAD)

    for box in (p1, p2, p3, p4):
        draw.rounded_rectangle(box, radius=12, fill=CARD, outline=BORDER, width=2)

    # =========================================================================
    # PANEL 1: L1 vs L2 vs L3 Frequency Spectrum Comparison
    # =========================================================================
    x0, y0, x1, y1 = p1
    draw.text((x0 + 20, y0 + 14), "1. Spatial Layers — Frequency Spectrum Comparison (L1 vs L2 vs L3)", fill=TXT, font=f_h2)
    draw.text((x0 + 20, y0 + 38), "Welch PSD (Hann 4096) on deterministic 4.0s OfflineAudioContext renders (Clear weather)", fill=MUTED, font=f_sm)

    px0, py0, px1, py1 = x0 + 68, y0 + 70, x1 - 24, y1 - 68
    draw.rectangle([px0, py0, px1, py1], fill=(12, 16, 26), outline=BORDER, width=1)

    f_min, f_max = 30.0, 12000.0
    db_min, db_max = -76.0, -4.0

    def fx(freq):
        t = (math.log10(max(f_min, min(f_max, freq))) - math.log10(f_min)) / (math.log10(f_max) - math.log10(f_min))
        return px0 + t * (px1 - px0)

    def fy(db):
        t = (max(db_min, min(db_max, db)) - db_min) / (db_max - db_min)
        return py1 - t * (py1 - py0)

    # Grid lines
    for f_tick in [30, 50, 100, 200, 500, 1000, 2000, 5000, 10000]:
        gx = fx(f_tick)
        draw.line([gx, py0, gx, py1], fill=GRID, width=1)
        lbl = f"{f_tick // 1000}k" if f_tick >= 1000 else str(f_tick)
        draw.text((gx - 12, py1 + 6), lbl + "Hz", fill=MUTED, font=f_mono_sm)

    for db_tick in [-70, -60, -50, -40, -30, -20, -10]:
        gy = fy(db_tick)
        draw.line([px0, gy, px1, gy], fill=GRID, width=1)
        draw.text((x0 + 14, gy - 6), f"{db_tick:3d} dB", fill=MUTED, font=f_mono_sm)

    layer_meta = [
        ("L1", "L1 Continent (Wind + 55Hz Horizon Drone)", GOLD),
        ("L2", "L2 River Valley (River + Anvil + Birds)", CYAN),
        ("L3", "L3 River Harbor (Lapping + Wood Creak)", EMERALD),
    ]
    log_grid = np.geomspace(f_min, f_max, 360)

    for lname, _, col in layer_meta:
        freqs, psd = layer_psd[lname]
        # Convert PSD to smooth dB curve with edge-padded smoothing (zero boundary spikes)
        db_vals = 10.0 * np.log10(np.maximum(psd, 1e-12)) - 18.0
        interp_db = np.interp(log_grid, freqs, db_vals)
        kernel = np.array([0.1, 0.2, 0.4, 0.2, 0.1])
        smooth_db = np.convolve(np.pad(interp_db, 2, mode="edge"), kernel, mode="valid")
        pts = [(fx(float(fr)), fy(float(dv))) for fr, dv in zip(log_grid, smooth_db)]
        draw.line(pts, fill=col, width=3)

        # Draw spectral centroid marker line on top edge
        cent = metrics["layers"][lname]["centroid_hz"]
        cx = fx(cent)
        draw.line([cx, py0, cx, py0 + 18], fill=col, width=2)
        draw.polygon([(cx, py0 + 18), (cx - 5, py0 + 9), (cx + 5, py0 + 9)], fill=col)

    # Legend + Quantitative Stats Strip at bottom of Panel 1
    ly = y1 - 44
    for idx, (lname, label, col) in enumerate(layer_meta):
        st = metrics["layers"][lname]
        lx = x0 + 20 + idx * 300
        draw.rectangle([lx, ly + 4, lx + 12, ly + 16], fill=col)
        draw.text((lx + 18, ly), f"{lname}: Centroid {st['centroid_hz']:.0f}Hz", fill=col, font=f_smb)
        draw.text((lx + 18, ly + 16), f"RMS {st['rms']:.3f} · Mod {st['mod_index']:.2f} · Sub {st['band_share']['sub']*100:.0f}%", fill=MUTED, font=f_mono_sm)

    # =========================================================================
    # PANEL 2: 4 Weather Profiles Spectral Band Bars (Sub / Low / Mid / High)
    # =========================================================================
    x0, y0, x1, y1 = p2
    draw.text((x0 + 20, y0 + 14), "2. Weather Crossfade — Spectral Band Energy (Sub / Low / Mid / High)", fill=TXT, font=f_h2)
    draw.text((x0 + 20, y0 + 38), "Band RMS energy across Clear, Drizzle, Thunderstorm, and Blizzard (L1 base + L2 blizzard bird check)", fill=MUTED, font=f_sm)

    bx0, by0, bx1, by1 = x0 + 68, y0 + 74, x1 - 24, y1 - 72
    draw.rectangle([bx0, by0, bx1, by1], fill=(12, 16, 26), outline=BORDER, width=1)

    bands = [
        ("sub", "SUB\n20-120Hz"),
        ("low", "LOW\n120-500Hz"),
        ("mid", "MID\n500-2kHz"),
        ("high", "HIGH\n2k-12kHz"),
    ]
    weathers = [
        ("clear", "Clear", (130, 170, 210)),
        ("drizzle", "Drizzle", CYAN),
        ("thunderstorm", "Thunderstorm", CORAL),
        ("blizzard", "Blizzard", VIOLET),
    ]

    # Plot in dBFS mapped from -66 dB (floor) to -8 dB (ceiling) for crisp dynamic clarity
    b_db_min, b_db_max = -66.0, -8.0

    def by(db):
        t = (max(b_db_min, min(b_db_max, db)) - b_db_min) / (b_db_max - b_db_min)
        return by1 - t * (by1 - by0)

    for db_t in [-60, -50, -40, -30, -20, -10]:
        gy = by(db_t)
        draw.line([bx0, gy, bx1, gy], fill=GRID, width=1)
        draw.text((x0 + 14, gy - 6), f"{db_t:3d} dB", fill=MUTED, font=f_mono_sm)

    group_w = (bx1 - bx0) / len(bands)
    bar_w = (group_w - 44) / len(weathers)

    for bi, (bkey, blabel) in enumerate(bands):
        gx0 = bx0 + bi * group_w + 22
        for wi, (wkey, _, wcol) in enumerate(weathers):
            db_v = metrics["weathers"][wkey]["band_db"][bkey]
            rx0 = gx0 + wi * bar_w + 3
            rx1 = rx0 + bar_w - 6
            ry0 = min(by1 - 4, by(db_v))
            draw.rounded_rectangle([rx0, ry0, rx1, by1 - 1], radius=3, fill=wcol)
            draw.text((rx0 + 2, max(by0 + 2, ry0 - 15)), f"{db_v:.0f}", fill=TXT, font=f_mono_sm)
        # Band label
        parts = blabel.split("\n")
        cx = gx0 + (group_w - 44) / 2
        draw.text((cx - 18, by1 + 6), parts[0], fill=TXT, font=f_smb)
        draw.text((cx - 28, by1 + 21), parts[1], fill=MUTED, font=f_mono_sm)

    # Legend + Blizzard Bird Suppression Callout
    ly = y1 - 28
    for idx, (wkey, wlbl, wcol) in enumerate(weathers):
        lx = x0 + 22 + idx * 165
        draw.rectangle([lx, ly + 2, lx + 12, ly + 14], fill=wcol)
        rms_v = metrics["weathers"][wkey]["rms"]
        draw.text((lx + 18, ly + 1), f"{wlbl} ({rms_v:.3f})", fill=TXT, font=f_sm)

    # Blizzard callout badge top-right inside panel 2
    cb = [bx1 - 248, by0 + 10, bx1 - 10, by0 + 48]
    draw.rounded_rectangle(cb, radius=6, fill=(26, 20, 44), outline=VIOLET, width=1)
    draw.text((cb[0] + 10, cb[1] + 6), "Blizzard High-Q Howl + Ice", fill=VIOLET, font=f_smb)
    draw.text((cb[0] + 10, cb[1] + 22), f"L2 Birdsong Suppressed: {metrics['weather_L2_blizzard_birdCount']} chirps", fill=MUTED, font=f_mono_sm)

    # =========================================================================
    # PANEL 3: Lightning-to-Thunder Physical Speed-of-Sound Delay Waveform
    # =========================================================================
    x0, y0, x1, y1 = p3
    ts = metrics["thunder_515m"]
    draw.text((x0 + 20, y0 + 14), "3. Lightning-to-Thunder Physical Delay (d = 515 m, c = 343 m/s)", fill=TXT, font=f_h2)
    draw.text(
        (x0 + 20, y0 + 38),
        f"Expected {ts['expected_delay_sec']:.3f}s -> Measured onset {ts['measured_onset_sec']:.3f}s (err {ts['onset_error_sec']*1000:.1f}ms) · Stereo L/R rolling echoes",
        fill=MUTED,
        font=f_sm,
    )

    tx0, ty0, tx1, ty1 = x0 + 68, y0 + 74, x1 - 24, y1 - 58
    draw.rectangle([tx0, ty0, tx1, ty1], fill=(12, 16, 26), outline=BORDER, width=1)

    t_env, env_l, env_r, lt_l, lt_r, lt_sr = thunder_pack
    t_max = 5.2

    def tx(sec):
        return tx0 + max(0.0, min(1.0, sec / t_max)) * (tx1 - tx0)

    mid_y = (ty0 + ty1) / 2.0
    amp_h = (ty1 - ty0) * 0.44

    # Propagation delay shaded region [0, expected_delay]
    ex_x = tx(ts["expected_delay_sec"])
    draw.rectangle([tx(0.0), ty0 + 1, ex_x, ty1 - 1], fill=(22, 26, 40))

    # Time grid
    for sec in [0, 0.5, 1.0, 1.5, 2.0, 2.5, 3.0, 3.5, 4.0, 4.5, 5.0]:
        gx = tx(sec)
        draw.line([gx, ty0, gx, ty1], fill=GRID, width=1)
        draw.text((gx - 12, ty1 + 6), f"{sec:.1f}s", fill=MUTED, font=f_mono_sm)

    draw.line([tx0, mid_y, tx1, mid_y], fill=(50, 64, 88), width=1)
    draw.text((x0 + 14, ty0 + 12), "+L Ch", fill=CYAN, font=f_mono_sm)
    draw.text((x0 + 14, ty1 - 24), "-R Ch", fill=GOLD, font=f_mono_sm)
    draw.text((x0 + 22, mid_y - 6), "0.0", fill=MUTED, font=f_mono_sm)

    # Plot stereo waveform envelope (Left upward in CYAN, Right downward in GOLD) for instant stereo pan readability!
    cols = int(tx1 - tx0)
    n_tot = int(min(len(lt_l), t_max * lt_sr))
    spp = max(1, n_tot // cols)
    for c in range(cols):
        i0 = c * spp
        i1 = min(n_tot, i0 + spp)
        pk_l = float(np.max(np.abs(lt_l[i0:i1]))) if i1 > i0 else 0.0
        pk_r = float(np.max(np.abs(lt_r[i0:i1]))) if i1 > i0 else 0.0
        x = tx0 + c
        if pk_l > 0.002:
            draw.line([x, mid_y - pk_l * amp_h, x, mid_y], fill=(52, 165, 210), width=1)
        if pk_r > 0.002:
            draw.line([x, mid_y, x, mid_y + pk_r * amp_h], fill=(215, 152, 62), width=1)

    # Smooth L/R RMS envelope overlay lines
    pts_l = [(tx(float(tt)), mid_y - float(ev) * amp_h * 1.45) for tt, ev in zip(t_env, env_l) if tt <= t_max]
    pts_r = [(tx(float(tt)), mid_y + float(ev) * amp_h * 1.45) for tt, ev in zip(t_env, env_r) if tt <= t_max]
    if len(pts_l) > 2:
        draw.line(pts_l, fill=CYAN, width=2)
        draw.line(pts_r, fill=GOLD, width=2)

    # Markers: Flash t=0, Thunder onset t=1.50s, Canyon Echoes
    draw.line([tx(0.0) + 1, ty0, tx(0.0) + 1, ty1], fill=GOLD, width=2)
    draw.text((tx(0.05), ty0 + 8), "t=0.00s Flash", fill=GOLD, font=f_smb)
    draw.text((tx(0.05), ty0 + 24), "(quiet air-snap)", fill=MUTED, font=f_mono_sm)

    # Arrow across propagation gap
    ay = ty0 + 58
    draw.line([tx(0.03), ay, ex_x - 3, ay], fill=GOLD, width=2)
    draw.polygon([(ex_x - 2, ay), (ex_x - 10, ay - 4), (ex_x - 10, ay + 4)], fill=GOLD)
    draw.text((tx(0.28), ay - 16), "515m / 343 m/s = 1.501s", fill=GOLD, font=f_mono_sm)

    on_x = tx(ts["measured_onset_sec"])
    draw.line([on_x, ty0, on_x, ty1], fill=CORAL, width=2)
    draw.text((on_x + 6, ty0 + 8), f"Crack Onset {ts['measured_onset_sec']:.3f}s", fill=CORAL, font=f_smb)
    draw.text((on_x + 6, ty0 + 24), f"(Left pan -0.55)", fill=CYAN, font=f_mono_sm)

    # Echo reflection annotations
    echo_ann = [
        (1.92, "Echo 1 (R)", GOLD, ty1 - 34),
        (2.46, "Echo 2 (L)", CYAN, ty0 + 48),
        (3.08, "Echo 3 (R)", GOLD, ty1 - 34),
    ]
    for esec, elbl, ecol, ey in echo_ann:
        ex = tx(esec)
        draw.line([ex, ty0 + 42, ex, ty1 - 40], fill=(70, 86, 112), width=1)
        draw.text((ex + 5, ey), elbl, fill=ecol, font=f_mono_sm)

    draw.text(
        (x0 + 20, y1 - 26),
        f"Peak |amp| = {ts['peak']:.3f} (<=0.99 PASS)  ·  Gap RMS = {ts['propagation_gap_rms']:.5f}  ·  Crack L/R = {ts['crack_lr_rms'][0]:.2f}/{ts['crack_lr_rms'][1]:.2f} -> Echo1 L/R = {ts['echo1_lr_rms'][0]:.2f}/{ts['echo1_lr_rms'][1]:.2f}",
        fill=MUTED,
        font=f_mono_sm,
    )

    # =========================================================================
    # PANEL 4: Raid Horn & Wonder Chime STFT Spectrograms + Envelopes
    # =========================================================================
    x0, y0, x1, y1 = p4
    draw.text((x0 + 20, y0 + 14), "4. Event & Ceremony Stingers — STFT Spectrograms & Decay", fill=TXT, font=f_h2)
    draw.text((x0 + 20, y0 + 38), "Bronze Age Raid Horn (92.5Hz brass formants + echo) & Wonder Chime (D4/A4 temple bells + Dmaj9 choir)", fill=MUTED, font=f_sm)

    lut = magma_lut()
    sx0, sx1 = x0 + 68, x1 - 24
    sub_h = (y1 - y0 - 118) // 2
    top_box = (sx0, y0 + 70, sx1, y0 + 70 + sub_h)
    bot_box = (sx0, y0 + 70 + sub_h + 34, sx1, y0 + 70 + sub_h * 2 + 34)

    stingers_plot = [
        ("Bronze Raid Horn", horn_pack, top_box, 1800.0, metrics["stingers"]["raid_horn"],
         f"f0=92.5Hz | Peaks: {', '.join(str(int(f))+'Hz' for f,_ in metrics['stingers']['raid_horn']['top_peaks_hz_db'][:4])} | Peak {metrics['stingers']['raid_horn']['peak']:.2f}"),
        ("Wonder Ceremony Chime", chime_pack, bot_box, 2600.0, metrics["stingers"]["wonder_chime"],
         f"Dmaj9 + Bells | Peaks: {', '.join(str(int(f))+'Hz' for f,_ in metrics['stingers']['wonder_chime']['top_peaks_hz_db'][:4])} | Peak {metrics['stingers']['wonder_chime']['peak']:.2f}"),
    ]

    for title, (sig, sr), (bx0_, by0_, bx1_, by1_), max_hz, sstat, meta_txt in stingers_plot:
        freqs_s, stft_db = compute_stft_db(sig, sr, nfft=2048, hop=256, max_hz=max_hz)
        # Normalize [-72 dB .. -12 dB] -> [0 .. 255], flip vertically (low freq at bottom)
        norm = np.clip((stft_db - (-72.0)) / 60.0, 0.0, 1.0)
        idx_map = (norm[::-1, :] * 255.0).astype(np.uint8)
        rgb = lut[idx_map]
        sw, sh = bx1_ - bx0_, by1_ - by0_
        spec_img = Image.fromarray(rgb, mode="RGB").resize((sw, sh), resample=Image.BILINEAR)
        img.paste(spec_img, (bx0_, by0_))
        draw.rectangle([bx0_, by0_, bx1_, by1_], outline=BORDER, width=1)

        # Overlay subtle time-domain RMS envelope at bottom of spectrogram
        te, ev = rms_envelope(sig, sr, win_ms=20.0, hop_ms=10.0)
        dur_s = len(sig) / sr
        ev_max = float(np.max(ev)) + 1e-9
        epts = [
            (bx0_ + (float(tt) / dur_s) * sw, by1_ - 3 - (float(v) / ev_max) * (sh * 0.28))
            for tt, v in zip(te, ev)
        ]
        if len(epts) > 2:
            draw.line(epts, fill=(255, 255, 255), width=2)

        # Sub-panel label bar
        draw.text((bx0_, by0_ - 16), title, fill=GOLD if "Horn" in title else CYAN, font=f_smb)
        draw.text((bx0_ + 196, by0_ - 15), meta_txt, fill=MUTED, font=f_mono_sm)

        # Y-axis frequency ticks
        for frac in (0.0, 0.5, 1.0):
            hz_lbl = int(round(max_hz * (1.0 - frac)))
            gy = by0_ + frac * (sh - 10)
            draw.text((x0 + 14, gy), f"{hz_lbl:4d}Hz", fill=MUTED, font=f_mono_sm)

        # X-axis time ticks on bottom spectrogram
        if "Wonder" in title:
            for sec in [0, 1, 2, 3, 4, 5]:
                if sec <= dur_s + 0.1:
                    gx = bx0_ + (sec / dur_s) * sw
                    draw.text((gx - 8, by1_ + 4), f"{sec}s", fill=MUTED, font=f_mono_sm)

    # Footer watermark
    draw.text(
        (28, H - 24),
        "Starfire Tech Frontier Lab · M4 Procedural Web Audio Soundscape · window.TechLabAudio v1.0.0 · Generated via Playwright Chromium OfflineAudioContext + NumPy/PIL",
        fill=(96, 112, 138),
        font=f_mono_sm,
    )

    img.save(out_path, format="PNG", optimize=True)


if __name__ == "__main__":
    if len(sys.argv) >= 3 and sys.argv[1] == "--analyze":
        analyze_and_plot(sys.argv[2])
    else:
        run_browser_capture()
