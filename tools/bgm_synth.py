"""
Cozy Game BGM Synthesis & Studio DSP Engine (44.1 kHz Stereo).
Pure NumPy + SciPy physical modeling, subtractive/FM synthesis, and
seamless loop-wrapped stereo effects (reverb, ping-pong delay, chorus, warmth).
"""

import math
import os
import wave
import numpy as np
from scipy import signal

SR = 44100


def midi_to_hz(note: float) -> float:
    return 440.0 * (2.0 ** ((note - 69.0) / 12.0))


def _lowpass(x: np.ndarray, cutoff_hz: float, order: int = 2) -> np.ndarray:
    nyq = SR * 0.5
    norm = max(0.001, min(0.99, cutoff_hz / nyq))
    sos = signal.butter(order, norm, btype="low", output="sos")
    return signal.sosfilt(sos, x)


def _highpass(x: np.ndarray, cutoff_hz: float, order: int = 2) -> np.ndarray:
    nyq = SR * 0.5
    norm = max(0.001, min(0.99, cutoff_hz / nyq))
    sos = signal.butter(order, norm, btype="high", output="sos")
    return signal.sosfilt(sos, x)


def _bandpass(x: np.ndarray, low_hz: float, high_hz: float, order: int = 2) -> np.ndarray:
    nyq = SR * 0.5
    lo = max(0.001, min(0.98, low_hz / nyq))
    hi = max(lo + 0.002, min(0.99, high_hz / nyq))
    sos = signal.butter(order, [lo, hi], btype="band", output="sos")
    return signal.sosfilt(sos, x)


def _adsr(n_samples: int, attack: float, decay: float, sustain: float, release: float) -> np.ndarray:
    env = np.zeros(n_samples, dtype=np.float64)
    a = max(1, int(attack * SR))
    d = max(1, int(decay * SR))
    r = max(1, int(release * SR))
    if a + r >= n_samples:
        a = max(1, n_samples // 3)
        r = max(1, n_samples - a)
        env[:a] = np.linspace(0.0, 1.0, a)
        env[a:] = np.linspace(1.0, 0.0, n_samples - a)
        return env
    s_end = max(a, n_samples - r)
    env[:a] = np.linspace(0.0, 1.0, a) ** 0.8
    d_end = min(s_end, a + d)
    if d_end > a:
        t_d = np.linspace(0.0, 1.0, d_end - a)
        env[a:d_end] = sustain + (1.0 - sustain) * np.exp(-4.5 * t_d)
    if s_end > d_end:
        env[d_end:s_end] = sustain
    if n_samples > s_end:
        t_r = np.linspace(0.0, 1.0, n_samples - s_end)
        env[s_end:] = env[s_end - 1] * np.exp(-5.5 * t_r)
        # Ensure clean zero at end
        fade = min(64, n_samples - s_end)
        env[-fade:] *= np.linspace(1.0, 0.0, fade)
    return env


def _pan_stereo(mono: np.ndarray, pan: float = 0.0) -> np.ndarray:
    """Equal-power panning: pan in [-1.0 (L), +1.0 (R)]. Returns shape (N, 2)."""
    angle = (max(-1.0, min(1.0, pan)) + 1.0) * (math.pi * 0.25)
    out = np.empty((len(mono), 2), dtype=np.float64)
    out[:, 0] = mono * math.cos(angle)
    out[:, 1] = mono * math.sin(angle)
    return out


# ---------------------------------------------------------------------------
# Instrument Synthesizers (return mono float64 arrays)
# ---------------------------------------------------------------------------

def synth_rhodes(midi_note: float, dur: float, vel: float = 0.8) -> np.ndarray:
    """Warm Fender Rhodes electric piano with gentle FM bell tine and soft harmonics."""
    f = midi_to_hz(midi_note)
    rel = 0.28
    n = int((dur + rel) * SR)
    t = np.arange(n, dtype=np.float64) / SR
    # Warm body
    body_env = np.exp(-t * (1.35 + (midi_note - 48) * 0.018))
    # Bell tine transient (classic Rhodes bark/shimmer)
    tine_env = np.exp(-t * 16.0) * (0.28 + 0.45 * vel)
    tine_fm = np.sin(2.0 * np.pi * f * t + tine_env * 1.4 * np.sin(2.0 * np.pi * (f * 7.0) * t))
    sig = (
        0.72 * np.sin(2.0 * np.pi * f * t)
        + 0.20 * np.sin(2.0 * np.pi * (2.0 * f) * t) * np.exp(-t * 2.4)
        + 0.06 * np.sin(2.0 * np.pi * (3.0 * f) * t) * np.exp(-t * 4.5)
        + 0.16 * tine_fm * tine_env
    ) * body_env
    # Gentle tremolo
    trem = 1.0 - 0.06 * (0.5 + 0.5 * np.sin(2.0 * np.pi * 4.2 * t))
    sig *= trem
    env = _adsr(n, 0.006, 0.25, 0.72, rel)
    sig = _lowpass(sig * env, min(4200.0, f * 7.5 + 1400.0), order=2)
    return sig * vel * 0.52


def synth_wurlitzer(midi_note: float, dur: float, vel: float = 0.8) -> np.ndarray:
    """Bouncy, slightly warm-barky Wurlitzer reed electric piano."""
    f = midi_to_hz(midi_note)
    rel = 0.18
    n = int((dur + rel) * SR)
    t = np.arange(n, dtype=np.float64) / SR
    decay = np.exp(-t * (2.2 + max(0, midi_note - 50) * 0.02))
    reed = (
        0.68 * np.sin(2.0 * np.pi * f * t)
        + 0.26 * np.sin(2.0 * np.pi * (2.0 * f) * t) * np.exp(-t * 2.8)
        + 0.14 * np.sin(2.0 * np.pi * (3.0 * f) * t) * np.exp(-t * 5.0)
        + 0.08 * np.sin(2.0 * np.pi * (5.0 * f) * t) * np.exp(-t * 14.0)
    ) * decay
    # Soft reed saturation on louder velocities
    reed = np.tanh(reed * (1.2 + 0.9 * vel)) / (1.2 + 0.4 * vel)
    env = _adsr(n, 0.004, 0.18, 0.60, rel)
    sig = _lowpass(reed * env, min(5200.0, f * 8.0 + 1800.0), order=2)
    return sig * vel * 0.50


def synth_nylon_guitar(midi_note: float, dur: float, vel: float = 0.8, rng=None) -> np.ndarray:
    """Karplus-Strong physical-modeled nylon acoustic guitar."""
    if rng is None:
        rng = np.random.default_rng(int(midi_note * 100) + 7)
    f = midi_to_hz(midi_note)
    rel = 0.32
    n = int((dur + rel) * SR)
    period = max(2, int(round(SR / f)))
    # Warm filtered pluck excitation
    burst = rng.uniform(-1.0, 1.0, period)
    # Smooth the burst for warm nylon finger-pluck (not harsh steel pick)
    burst = np.convolve(burst, [0.25, 0.5, 0.25], mode="same")
    burst -= np.mean(burst)

    # Karplus-Strong delay loop (vectorized block-by-block per period!)
    buf = np.zeros(n + period + 2, dtype=np.float64)
    buf[1 : 1 + period] = burst
    # Damping factor: slightly brighter on higher velocity, warm overall
    damp = 0.9962 - (midi_note - 40) * 0.00004
    damp = max(0.990, min(0.9978, damp))
    pos = 1 + period
    end_total = n + 1
    while pos < end_total:
        end = min(pos + period, end_total)
        chunk_len = end - pos
        prev = buf[pos - period : pos - period + chunk_len]
        prev_shift = buf[pos - period - 1 : pos - period - 1 + chunk_len]
        buf[pos:end] = damp * (0.55 * prev + 0.45 * prev_shift)
        pos = end

    sig = buf[1 : 1 + n]
    # Soft attack and release
    env = _adsr(n, 0.004, 0.3, 0.85, rel)
    sig = sig * env
    # Subtle acoustic body warmth
    sig = _lowpass(sig, 3600.0, order=2) + 0.22 * _bandpass(sig, 100.0, 260.0, order=2)
    peak = np.max(np.abs(sig)) + 1e-9
    return (sig / peak) * vel * 0.42


def synth_kalimba(midi_note: float, dur: float, vel: float = 0.8) -> np.ndarray:
    """Warm wooden kalimba / thumb piano with delicate tine shimmer."""
    f = midi_to_hz(midi_note)
    rel = 0.35
    n = int((dur + rel) * SR)
    t = np.arange(n, dtype=np.float64) / SR
    sig = (
        0.78 * np.sin(2.0 * np.pi * f * t) * np.exp(-t * 3.8)
        + 0.16 * np.sin(2.0 * np.pi * (2.0 * f) * t) * np.exp(-t * 9.5)
        + 0.11 * np.sin(2.0 * np.pi * (2.92 * f) * t) * np.exp(-t * 22.0)
        + 0.08 * np.sin(2.0 * np.pi * (4.1 * f) * t) * np.exp(-t * 34.0)
    )
    # Soft thumb pluck transient
    click = np.exp(-t * 140.0) * np.sin(2.0 * np.pi * 240.0 * t) * 0.12
    env = _adsr(n, 0.003, 0.12, 0.75, rel)
    return _lowpass((sig + click) * env, 6500.0, order=2) * vel * 0.46


def synth_celesta(midi_note: float, dur: float, vel: float = 0.8) -> np.ndarray:
    """Delicate music-box / celesta bell tone."""
    f = midi_to_hz(midi_note)
    rel = 0.55
    n = int((dur + rel) * SR)
    t = np.arange(n, dtype=np.float64) / SR
    sig = (
        0.75 * np.sin(2.0 * np.pi * f * t) * np.exp(-t * 2.4)
        + 0.22 * np.sin(2.0 * np.pi * (2.0 * f) * t) * np.exp(-t * 5.2)
        + 0.10 * np.sin(2.0 * np.pi * (3.0 * f) * t) * np.exp(-t * 10.0)
        + 0.06 * np.sin(2.0 * np.pi * (4.02 * f) * t) * np.exp(-t * 18.0)
    )
    env = _adsr(n, 0.002, 0.15, 0.8, rel)
    return _lowpass(sig * env, 8500.0, order=2) * vel * 0.40


def synth_marimba(midi_note: float, dur: float, vel: float = 0.8) -> np.ndarray:
    """Warm wooden marimba with soft yarn-mallet attack."""
    f = midi_to_hz(midi_note)
    rel = 0.22
    n = int((dur + rel) * SR)
    t = np.arange(n, dtype=np.float64) / SR
    sig = (
        0.82 * np.sin(2.0 * np.pi * f * t) * np.exp(-t * 5.2)
        + 0.22 * np.sin(2.0 * np.pi * (4.0 * f) * t) * np.exp(-t * 28.0)
        + 0.06 * np.sin(2.0 * np.pi * (2.0 * f) * t) * np.exp(-t * 12.0)
    )
    env = _adsr(n, 0.004, 0.1, 0.7, rel)
    return _lowpass(sig * env, 4800.0, order=2) * vel * 0.50


def synth_vibraphone(midi_note: float, dur: float, vel: float = 0.8) -> np.ndarray:
    """Smooth jazz vibraphone with gentle motor tremolo."""
    f = midi_to_hz(midi_note)
    rel = 0.45
    n = int((dur + rel) * SR)
    t = np.arange(n, dtype=np.float64) / SR
    trem = 1.0 - 0.18 * (0.5 + 0.5 * np.sin(2.0 * np.pi * 5.1 * t))
    sig = (
        0.80 * np.sin(2.0 * np.pi * f * t) * np.exp(-t * 1.4)
        + 0.18 * np.sin(2.0 * np.pi * (4.0 * f) * t) * np.exp(-t * 14.0)
        + 0.05 * np.sin(2.0 * np.pi * (2.0 * f) * t) * np.exp(-t * 4.5)
    ) * trem
    env = _adsr(n, 0.005, 0.2, 0.8, rel)
    return _lowpass(sig * env, 5500.0, order=2) * vel * 0.44


def synth_flute(midi_note: float, dur: float, vel: float = 0.8, rng=None) -> np.ndarray:
    """Warm, cozy breathy flute / ocarina lead with delayed vibrato."""
    if rng is None:
        rng = np.random.default_rng(int(midi_note * 31))
    f = midi_to_hz(midi_note)
    rel = 0.14
    n = int((dur + rel) * SR)
    t = np.arange(n, dtype=np.float64) / SR
    vib_depth = np.clip((t - 0.12) / 0.25, 0.0, 1.0) * 0.0045
    phase = 2.0 * np.pi * f * t + (2.0 * np.pi * f / 5.2) * vib_depth * np.sin(2.0 * np.pi * 5.2 * t)
    tone = (
        0.78 * np.sin(phase)
        + 0.16 * np.sin(2.0 * phase)
        + 0.05 * np.sin(3.0 * phase)
    )
    # Soft breath air
    breath = _bandpass(rng.standard_normal(n), max(400.0, f * 0.7), min(6000.0, f * 3.5), order=2)
    breath_env = np.exp(-t * 14.0) * 0.14 + 0.035
    sig = tone + breath * breath_env
    env = _adsr(n, 0.065, 0.12, 0.82, rel)
    return _lowpass(sig * env, 4600.0, order=2) * vel * 0.36


def synth_warm_pad(midi_note: float, dur: float, vel: float = 0.7, brightness: float = 1600.0) -> np.ndarray:
    """Lush detuned analog poly-synth pad."""
    f = midi_to_hz(midi_note)
    rel = 0.55
    n = int((dur + rel) * SR)
    t = np.arange(n, dtype=np.float64) / SR
    sig = np.zeros(n, dtype=np.float64)
    # 3 detuned soft-saw oscillators
    for cents, gain in [(-8.0, 0.34), (0.0, 0.36), (8.0, 0.34)]:
        fd = f * (2.0 ** (cents / 1200.0))
        # Band-limited warm saw (first 7 harmonics)
        osc = np.zeros(n, dtype=np.float64)
        for h in range(1, 8):
            if fd * h < SR * 0.42:
                osc += (1.0 / (h ** 1.15)) * np.sin(2.0 * np.pi * fd * h * t + h * 0.3)
        sig += osc * gain
    env = _adsr(n, 0.22, 0.35, 0.78, rel)
    sig = _lowpass(sig * env, brightness, order=3)
    return sig * vel * 0.30


def synth_dream_lead(midi_note: float, dur: float, vel: float = 0.8, brightness: float = 2800.0) -> np.ndarray:
    """Silky city-pop / dream-pop analog lead with gentle vibrato and chorus shimmer."""
    f = midi_to_hz(midi_note)
    rel = 0.24
    n = int((dur + rel) * SR)
    t = np.arange(n, dtype=np.float64) / SR
    vib_amt = np.clip((t - 0.10) / 0.22, 0.0, 1.0) * 0.005
    vib = np.sin(2.0 * np.pi * 5.4 * t) * vib_amt
    sig = np.zeros(n, dtype=np.float64)
    for cents, gain in [(-5.0, 0.5), (5.0, 0.5)]:
        fd = f * (2.0 ** (cents / 1200.0))
        ph = 2.0 * np.pi * fd * t + (fd / 5.4) * vib
        osc = (
            0.70 * np.sin(ph)
            + 0.24 * np.sin(2.0 * ph)
            + 0.12 * np.sin(3.0 * ph)
            + 0.06 * np.sin(4.0 * ph)
            + 0.03 * np.sin(5.0 * ph)
        )
        sig += osc * gain
    env = _adsr(n, 0.025, 0.18, 0.78, rel)
    sig = _lowpass(sig * env, brightness, order=2)
    return sig * vel * 0.38


def synth_brass_stab(midi_note: float, dur: float, vel: float = 0.8) -> np.ndarray:
    """Warm cozy synth-brass / city-pop horn."""
    f = midi_to_hz(midi_note)
    rel = 0.14
    n = int((dur + rel) * SR)
    t = np.arange(n, dtype=np.float64) / SR
    sig = np.zeros(n, dtype=np.float64)
    for cents in [-6.0, 6.0]:
        fd = f * (2.0 ** (cents / 1200.0))
        for h in range(1, 9):
            if fd * h < SR * 0.42:
                # Slight brassy swell on upper harmonics
                h_env = np.clip(t / (0.025 + h * 0.006), 0.0, 1.0)
                sig += (0.5 / (h ** 0.95)) * h_env * np.sin(2.0 * np.pi * fd * h * t)
    env = _adsr(n, 0.028, 0.15, 0.72, rel)
    sig = _lowpass(sig * env, 2600.0, order=2)
    return sig * vel * 0.30


def synth_upright_bass(midi_note: float, dur: float, vel: float = 0.85) -> np.ndarray:
    """Warm woody acoustic upright bass."""
    f = midi_to_hz(midi_note)
    rel = 0.16
    n = int((dur + rel) * SR)
    t = np.arange(n, dtype=np.float64) / SR
    # Slight pitch settle on finger pluck
    pitch_mod = 1.0 + 0.012 * np.exp(-t * 38.0)
    phase = 2.0 * np.pi * f * np.cumsum(pitch_mod) / SR
    sig = (
        0.78 * np.sin(phase) * np.exp(-t * 2.1)
        + 0.28 * np.sin(2.0 * phase) * np.exp(-t * 4.5)
        + 0.10 * np.sin(3.0 * phase) * np.exp(-t * 9.0)
        + 0.04 * np.sin(4.0 * phase) * np.exp(-t * 18.0)
    )
    env = _adsr(n, 0.007, 0.22, 0.65, rel)
    return _lowpass(sig * env, 620.0, order=2) * vel * 0.62


def synth_funk_bass(midi_note: float, dur: float, vel: float = 0.85) -> np.ndarray:
    """Punchy, warm electric / synth-funk bass."""
    f = midi_to_hz(midi_note)
    rel = 0.10
    n = int((dur + rel) * SR)
    t = np.arange(n, dtype=np.float64) / SR
    sub = 0.68 * np.sin(2.0 * np.pi * f * t)
    harm = np.zeros(n, dtype=np.float64)
    for h in range(2, 7):
        harm += (0.55 / h) * np.sin(2.0 * np.pi * f * h * t) * np.exp(-t * (2.5 + h * 2.0))
    sig = np.tanh((sub + harm) * 1.35)
    env = _adsr(n, 0.004, 0.14, 0.68, rel)
    return _lowpass(sig * env, 1100.0, order=2) * vel * 0.56


def synth_sub_synth_bass(midi_note: float, dur: float, vel: float = 0.85) -> np.ndarray:
    """Deep, lush Juno-style night synth bass."""
    f = midi_to_hz(midi_note)
    rel = 0.14
    n = int((dur + rel) * SR)
    t = np.arange(n, dtype=np.float64) / SR
    sig = 0.72 * np.sin(2.0 * np.pi * f * t)
    for h in range(2, 6):
        sig += (0.38 / (h ** 1.1)) * np.sin(2.0 * np.pi * f * h * t) * np.exp(-t * (1.8 + h * 1.4))
    env = _adsr(n, 0.006, 0.20, 0.75, rel)
    return _lowpass(sig * env, 850.0, order=3) * vel * 0.58


# ---------------------------------------------------------------------------
# Cozy Drum & Percussion Synthesizers
# ---------------------------------------------------------------------------

def synth_kick(vel: float = 0.85, punchy: bool = False) -> np.ndarray:
    n = int(0.28 * SR)
    t = np.arange(n, dtype=np.float64) / SR
    start_f = 155.0 if punchy else 120.0
    end_f = 48.0 if punchy else 44.0
    freq = end_f + (start_f - end_f) * np.exp(-t * (38.0 if punchy else 28.0))
    phase = 2.0 * np.pi * np.cumsum(freq) / SR
    body = np.sin(phase) * np.exp(-t * (11.5 if punchy else 13.0))
    click = np.sin(2.0 * np.pi * 1600.0 * t) * np.exp(-t * 220.0) * (0.12 if punchy else 0.05)
    sig = np.tanh((body + click) * 1.25)
    return _lowpass(sig, 3200.0, order=2) * vel * 0.62


def synth_snare_brush(vel: float = 0.7, rng=None) -> np.ndarray:
    if rng is None:
        rng = np.random.default_rng(101)
    n = int(0.24 * SR)
    t = np.arange(n, dtype=np.float64) / SR
    noise = _bandpass(rng.standard_normal(n), 1400.0, 6800.0, order=2)
    env = (1.0 - np.exp(-t * 70.0)) * np.exp(-t * 14.0)
    body = np.sin(2.0 * np.pi * 185.0 * t) * np.exp(-t * 26.0) * 0.16
    return (noise * env * 0.42 + body) * vel


def synth_snare_crisp(vel: float = 0.8, rng=None) -> np.ndarray:
    if rng is None:
        rng = np.random.default_rng(102)
    n = int(0.22 * SR)
    t = np.arange(n, dtype=np.float64) / SR
    body = np.sin(2.0 * np.pi * (190.0 + 70.0 * np.exp(-t * 50.0)) * t) * np.exp(-t * 20.0)
    noise = _bandpass(rng.standard_normal(n), 1600.0, 9500.0, order=2) * np.exp(-t * 16.0)
    return np.tanh((body * 0.45 + noise * 0.55) * 1.15) * vel * 0.55


def synth_rim(vel: float = 0.7) -> np.ndarray:
    n = int(0.08 * SR)
    t = np.arange(n, dtype=np.float64) / SR
    sig = (
        0.65 * np.sin(2.0 * np.pi * 430.0 * t) * np.exp(-t * 70.0)
        + 0.45 * np.sin(2.0 * np.pi * 1240.0 * t) * np.exp(-t * 110.0)
    )
    return sig * vel * 0.42


def synth_hihat(vel: float = 0.5, open_hat: bool = False, rng=None) -> np.ndarray:
    if rng is None:
        rng = np.random.default_rng(103)
    dur = 0.24 if open_hat else 0.065
    n = int(dur * SR)
    t = np.arange(n, dtype=np.float64) / SR
    noise = _highpass(rng.standard_normal(n), 6800.0, order=3)
    decay = 13.0 if open_hat else 58.0
    env = (1.0 - np.exp(-t * 450.0)) * np.exp(-t * decay)
    return noise * env * vel * 0.26


def synth_shaker(vel: float = 0.45, rng=None) -> np.ndarray:
    if rng is None:
        rng = np.random.default_rng(104)
    n = int(0.09 * SR)
    t = np.arange(n, dtype=np.float64) / SR
    noise = _bandpass(rng.standard_normal(n), 4200.0, 11500.0, order=2)
    env = np.sin(np.pi * np.clip(t / 0.075, 0.0, 1.0)) ** 1.4 * np.exp(-t * 18.0)
    return noise * env * vel * 0.24


def synth_woodblock(vel: float = 0.6, high: bool = True) -> np.ndarray:
    n = int(0.09 * SR)
    t = np.arange(n, dtype=np.float64) / SR
    f = 960.0 if high else 740.0
    sig = (
        0.8 * np.sin(2.0 * np.pi * f * t) * np.exp(-t * 52.0)
        + 0.25 * np.sin(2.0 * np.pi * (f * 2.1) * t) * np.exp(-t * 95.0)
    )
    return sig * vel * 0.34


# ---------------------------------------------------------------------------
# Stereo Studio Effects (applied to 2-loop buffer, then sliced to 2nd loop!)
# ---------------------------------------------------------------------------

def apply_ping_pong_delay(stereo: np.ndarray, delay_sec: float, feedback: float = 0.30, mix: float = 0.22) -> np.ndarray:
    d = max(1, int(delay_sec * SR))
    n = len(stereo)
    wet = np.zeros_like(stereo)
    # 5 taps of ping-pong with warm lowpass per tap
    tap = stereo.copy()
    gain = 1.0
    for k in range(1, 6):
        gain *= feedback
        shift = d * k
        if shift >= n:
            break
        tap = np.column_stack([_lowpass(tap[:, 0], 3400.0, 1), _lowpass(tap[:, 1], 3400.0, 1)])
        if k % 2 == 1:
            # Swap L/R for ping-pong
            wet[shift:, 0] += tap[:-shift, 1] * gain
            wet[shift:, 1] += tap[:-shift, 0] * gain
        else:
            wet[shift:, 0] += tap[:-shift, 0] * gain
            wet[shift:, 1] += tap[:-shift, 1] * gain
    return stereo + wet * mix


def apply_stereo_reverb(stereo: np.ndarray, mix: float = 0.22, decay: float = 0.72, damping_hz: float = 3600.0) -> np.ndarray:
    """Warm Schroeder-style stereo reverb (vectorized comb + allpass)."""
    n = len(stereo)
    # Prime-ish delay lengths in samples (~29ms to 48ms)
    combs_l = [1307, 1559, 1789, 2029]
    combs_r = [1361, 1607, 1847, 2089]
    allpass_d = [241, 557]

    def _comb(x: np.ndarray, d: int, g: float) -> np.ndarray:
        # Vectorized O(N) block-by-block comb filter: y[n] = x[n-d] + g * y[n-d]
        y = np.zeros(n, dtype=np.float64)
        for pos in range(d, n, d):
            end = min(pos + d, n)
            span = end - pos
            y[pos:end] = x[pos - d : pos - d + span] + g * y[pos - d : pos - d + span]
        return y

    def _allpass(x: np.ndarray, d: int, g: float = 0.5) -> np.ndarray:
        # Vectorized O(N) block-by-block allpass: y[n] = -g*x[n] + x[n-d] + g*y[n-d]
        y = np.zeros(n, dtype=np.float64)
        first = min(d, n)
        y[:first] = -g * x[:first]
        for pos in range(d, n, d):
            end = min(pos + d, n)
            span = end - pos
            y[pos:end] = -g * x[pos:end] + x[pos - d : pos - d + span] + g * y[pos - d : pos - d + span]
        return y

    # Pre-filter reverb send so bass doesn't muddy the room
    send_l = _highpass(_lowpass(stereo[:, 0], damping_hz, 2), 180.0, 2)
    send_r = _highpass(_lowpass(stereo[:, 1], damping_hz, 2), 180.0, 2)
    # Cross-feed slightly for spacious stereo image
    in_l = 0.75 * send_l + 0.25 * send_r
    in_r = 0.75 * send_r + 0.25 * send_l

    wet_l = sum(_comb(in_l, d, decay) for d in combs_l) * 0.25
    wet_r = sum(_comb(in_r, d, decay) for d in combs_r) * 0.25
    for d in allpass_d:
        wet_l = _allpass(wet_l, d, 0.5)
        wet_r = _allpass(wet_r, d + 17, 0.5)

    wet_l = _lowpass(wet_l, damping_hz, 1)
    wet_r = _lowpass(wet_r, damping_hz, 1)
    out = stereo.copy()
    out[:, 0] += wet_l * mix
    out[:, 1] += wet_r * mix
    return out


def apply_vinyl_warmth(stereo: np.ndarray, amount: float = 0.003, rng=None) -> np.ndarray:
    """Subtle cozy room air & ultra-soft tape/vinyl texture."""
    if rng is None:
        rng = np.random.default_rng(42)
    n = len(stereo)
    hiss = _bandpass(rng.standard_normal((n, 2)), 1800.0, 7500.0, order=1) * amount
    return stereo + hiss


# ---------------------------------------------------------------------------
# Track Mixer & Seamless Loop Renderer
# ---------------------------------------------------------------------------

class CozyTrack:
    """Multi-bus stereo mixer with seamless 2-pass loop rendering."""

    def __init__(self, bpm: float, bars: int, beats_per_bar: int = 4, swing: float = 0.0, seed: int = 1):
        self.bpm = bpm
        self.bars = bars
        self.beats_per_bar = beats_per_bar
        self.beat_sec = 60.0 / bpm
        self.loop_beats = bars * beats_per_bar
        self.loop_sec = self.loop_beats * self.beat_sec
        self.loop_samples = int(round(self.loop_sec * SR))
        self.swing = swing  # 0.0 = straight, 0.16..0.28 = cozy jazz swing on 8th offbeats
        self.rng = np.random.default_rng(seed)
        # Separate buses so reverb/delay/sidechain can be tailored!
        self.bus_dry = np.zeros((self.loop_samples, 2), dtype=np.float64)     # bass, kick
        self.bus_music = np.zeros((self.loop_samples, 2), dtype=np.float64)   # chords, guitars, keys
        self.bus_lead = np.zeros((self.loop_samples, 2), dtype=np.float64)    # melody, sparkles
        self.bus_drums = np.zeros((self.loop_samples, 2), dtype=np.float64)   # snares, hats, perc

    def beat_to_sec(self, beat: float, humanize_ms: float = 0.0) -> float:
        # Apply swing to 8th-note offbeats (fractional part near 0.5)
        b = beat
        if self.swing > 0.0:
            frac = b % 1.0
            if abs(frac - 0.5) < 0.05:
                b += self.swing * 0.5
        t = b * self.beat_sec
        if humanize_ms > 0.0:
            t += self.rng.uniform(-humanize_ms, humanize_ms) * 0.001
        return t

    def add_sample(self, bus: np.ndarray, mono: np.ndarray, start_sec: float, pan: float = 0.0, gain: float = 1.0):
        st = _pan_stereo(mono * gain, pan)
        idx = int(round(start_sec * SR)) % self.loop_samples
        n = len(st)
        end = idx + n
        if end <= self.loop_samples:
            bus[idx:end] += st
        else:
            # Wrap tail seamlessly around loop boundary!
            first = self.loop_samples - idx
            bus[idx:] += st[:first]
            rem = n - first
            pos = 0
            while rem > 0:
                chunk = min(rem, self.loop_samples)
                bus[:chunk] += st[first + pos : first + pos + chunk]
                pos += chunk
                rem -= chunk

    def add_note(self, bus_name: str, synth_fn, midi_note: float, beat: float, dur_beats: float,
                 vel: float = 0.8, pan: float = 0.0, gain: float = 1.0, humanize_ms: float = 4.0, **kwargs):
        bus = getattr(self, f"bus_{bus_name}")
        t = self.beat_to_sec(beat, humanize_ms=humanize_ms)
        dur = max(0.04, dur_beats * self.beat_sec)
        v = max(0.1, min(1.0, vel * self.rng.uniform(0.95, 1.05)))
        sig = synth_fn(midi_note, dur, v, **kwargs)
        self.add_sample(bus, sig, t, pan=pan, gain=gain)

    def add_chord(self, bus_name: str, synth_fn, notes: list, beat: float, dur_beats: float,
                  vel: float = 0.72, strum_ms: float = 16.0, pan_spread: float = 0.35, gain: float = 1.0, **kwargs):
        bus = getattr(self, f"bus_{bus_name}")
        base_t = self.beat_to_sec(beat, humanize_ms=4.0)
        dur = max(0.05, dur_beats * self.beat_sec)
        count = max(1, len(notes))
        for i, note in enumerate(notes):
            offset = (i * strum_ms) * 0.001
            pan = 0.0 if count == 1 else -pan_spread + (2.0 * pan_spread) * (i / (count - 1))
            v = max(0.1, min(1.0, vel * self.rng.uniform(0.92, 1.05)))
            sig = synth_fn(note, dur, v, **kwargs)
            self.add_sample(bus, sig, base_t + offset, pan=pan, gain=gain / math.sqrt(count))

    def add_drum(self, bus_name: str, mono: np.ndarray, beat: float, pan: float = 0.0, gain: float = 1.0, humanize_ms: float = 3.0):
        bus = getattr(self, f"bus_{bus_name}")
        t = self.beat_to_sec(beat, humanize_ms=humanize_ms)
        self.add_sample(bus, mono, t, pan=pan, gain=gain)

    def render(self, reverb_mix: float = 0.24, reverb_decay: float = 0.74,
               lead_delay_beats: float = 0.75, lead_delay_mix: float = 0.18,
               sidechain_beats: float = 0.0, sidechain_depth: float = 0.0,
               vinyl: float = 0.0, target_rms: float = 0.16) -> np.ndarray:
        """Render 2-pass seamless stereo loop, apply studio FX, normalize, and slice 2nd pass."""
        # Tile 2x for natural wrap-around of all FX tails
        dry2 = np.vstack([self.bus_dry, self.bus_dry])
        mus2 = np.vstack([self.bus_music, self.bus_music])
        lead2 = np.vstack([self.bus_lead, self.bus_lead])
        drm2 = np.vstack([self.bus_drums, self.bus_drums])

        # Optional cozy sidechain pump on music + lead (e.g. lo-fi house)
        if sidechain_beats > 0.0 and sidechain_depth > 0.0:
            period_s = sidechain_beats * self.beat_sec
            t = np.arange(len(mus2), dtype=np.float64) / SR
            phase = (t % period_s) / period_s
            duck = 1.0 - sidechain_depth * np.exp(-phase * 7.0)
            mus2 *= duck[:, None]
            lead2 *= (1.0 - sidechain_depth * 0.55 * np.exp(-phase * 7.0))[:, None]

        # Ping-pong delay on lead bus
        if lead_delay_mix > 0.0 and lead_delay_beats > 0.0:
            lead2 = apply_ping_pong_delay(lead2, lead_delay_beats * self.beat_sec, feedback=0.32, mix=lead_delay_mix)

        # Stereo reverb on music + lead + light drum room
        rev_in = mus2 + lead2 * 1.15 + drm2 * 0.30
        rev_out = apply_stereo_reverb(rev_in, mix=reverb_mix, decay=reverb_decay, damping_hz=3500.0)
        # Re-combine: rev_out already contains rev_in + wet; adjust for dry/drums balance
        wet_only = rev_out - rev_in
        mix2 = dry2 + mus2 + lead2 + drm2 + wet_only

        # Subtle vinyl/room air
        if vinyl > 0.0:
            mix2 = apply_vinyl_warmth(mix2, amount=vinyl, rng=self.rng)

        # Slice the 2nd pass so every reverb/delay tail wraps seamlessly!
        out = mix2[self.loop_samples : 2 * self.loop_samples].copy()

        # Master bus polish: remove sub-28Hz DC/rumble, gentle tape warmth
        out[:, 0] = _highpass(out[:, 0], 28.0, order=2)
        out[:, 1] = _highpass(out[:, 1], 28.0, order=2)

        # Normalize to consistent cozy RMS loudness with safe peak ceiling
        rms = float(np.sqrt(np.mean(out ** 2))) + 1e-9
        out *= target_rms / rms
        # Warm soft-limiter to prevent any harsh digital clipping
        out = np.tanh(out * 0.92) / 0.92
        peak = float(np.max(np.abs(out))) + 1e-9
        if peak > 0.92:
            out *= 0.92 / peak

        # Micro-crossfade (4ms) at exact loop seam to guarantee zero click
        xf = int(0.004 * SR)
        if xf > 0 and xf * 2 < len(out):
            w = np.linspace(0.0, 1.0, xf)[:, None]
            # Blend end into start gently
            avg_edge = 0.5 * (out[0] + out[-1])
            out[:xf] = out[:xf] * w + avg_edge * (1.0 - w)
            out[-xf:] = out[-xf:] * (1.0 - w) + avg_edge * w

        return out


def save_wav(path: str, stereo: np.ndarray):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    pcm = np.clip(stereo * 32767.0, -32767.0, 32767.0).astype("<i2")
    with wave.open(path, "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(pcm.tobytes())
