"""Sound effects, synthesised once at start-up."""

from __future__ import annotations

import numpy as np
from kor.sound import SR, Sound


def _t(s):
    return np.arange(int(s * SR)) / SR


def _noise(rng, s, lo, hi):
    n = int(s * SR)
    f = np.fft.rfftfreq(n, 1 / SR)
    x = np.fft.irfft(np.fft.rfft(rng.standard_normal(n)) * ((f > lo) & (f < hi)), n)
    return x / (np.abs(x).max() + 1e-9)


def _decay(s, k, attack=0.002):
    t = _t(s)
    return np.minimum(1, t / attack) * np.exp(-k * t) * np.minimum(1, (s - t) / 0.01)


def _tone(s, f0, f1=None, k=0.0):
    t = _t(s)
    f = np.full_like(t, f0) if f1 is None else f1 + (f0 - f1) * np.exp(-k * t)
    return np.sin(2 * np.pi * np.cumsum(f) / SR)


def make():
    r = np.random.default_rng(7)
    N, D, T = (lambda *a: _noise(r, *a)), _decay, _tone

    def chime(notes, gap, s=0.9, k=5):
        out = np.zeros(int((s + gap * len(notes)) * SR))
        for i, f in enumerate(notes):
            x = (T(s, f) + 0.35 * T(s, 2.01 * f) + 0.12 * T(s, 3.02 * f)) * D(s, k, 0.004)
            a = int(i * gap * SR)
            out[a:a + len(x)] += x
        return out * 0.3

    horn_t = _t(2.4)
    horn = sum(np.sin(2 * np.pi * 98 * h * horn_t + 0.3 * np.sin(2 * np.pi * 5 * horn_t)) / h ** 1.2 for h in range(1, 9))
    horn *= np.minimum(1, horn_t / 0.25) * np.minimum(1, (2.4 - horn_t) / 0.7) * 0.22
    raw = {
        "shoot": 0.35 * N(0.16, 1200, 7000) * D(0.16, 34) + 0.35 * T(0.16, 320, 140, 30) * D(0.16, 26),
        "hit": 0.5 * N(0.12, 200, 2600) * D(0.12, 38) + 0.5 * T(0.12, 210, 80, 40) * D(0.12, 30),
        "thud": 0.25 * N(0.08, 150, 1400) * D(0.08, 50),
        "chop": 0.55 * N(0.14, 500, 3200) * D(0.14, 45) + 0.4 * T(0.14, 260, 150, 40) * D(0.14, 32),
        "mine": 0.3 * N(0.2, 2500, 9000) * D(0.2, 50) + 0.25 * (T(0.2, 1830) + T(0.2, 2710)) * D(0.2, 24),
        "crash": 0.6 * N(0.6, 90, 1800) * D(0.6, 8) + 0.4 * T(0.6, 110, 45, 8) * D(0.6, 7),
        "build": 0.5 * np.concatenate([N(0.1, 300, 2500) * D(0.1, 45), N(0.2, 250, 2200) * D(0.2, 38)]),
        "upgrade": chime((392, 523, 659), 0.08),
        "ember": 0.16 * (T(0.2, 1175) + 0.5 * T(0.2, 1760)) * D(0.2, 18, 0.004),
        "kill": 0.5 * T(0.28, 190, 60, 12) * D(0.28, 11) + 0.3 * N(0.28, 200, 1500) * D(0.28, 16),
        "ouch": 0.55 * T(0.2, 240, 110, 16) * D(0.2, 14) + 0.3 * N(0.2, 300, 1800) * D(0.2, 22),
        "bash": 0.5 * N(0.18, 120, 1500) * D(0.18, 26) + 0.4 * T(0.18, 130, 70, 20) * D(0.18, 20),
        "hearth": 0.5 * N(0.35, 700, 6000) * D(0.35, 13) + 0.5 * T(0.35, 95, 55, 10) * D(0.35, 9),
        "denied": 0.22 * T(0.14, 170, 140, 12) * D(0.14, 14, 0.006),
        "jump": 0.12 * N(0.1, 300, 1800) * D(0.1, 30),
        "land": 0.18 * N(0.08, 90, 700) * D(0.08, 40),
        "night": horn, "warlord": np.interp(np.arange(0, len(horn), 0.72), np.arange(len(horn)), horn) * 1.2,
        "day": chime((523, 659, 784, 1047), 0.16, 1.4, 3), "won": chime((392, 523, 659, 784, 1047, 1319), 0.18, 2.0, 2),
        "lost": chime((392, 330, 262, 196), 0.35, 2.0, 2), "fall": 0.6 * T(0.7, 220, 50, 4) * D(0.7, 4),
        "revive": chime((330, 494), 0.1),
        "move": 0.1 * T(0.05, 620) * D(0.05, 60), "ok": 0.16 * T(0.14, 660, 880, 60) * D(0.14, 24),       # the menus
        "change": 0.14 * T(0.07, 780) * D(0.07, 45), "back": 0.16 * T(0.14, 560, 370, 40) * D(0.14, 24),
    }
    return {k: Sound(v) for k, v in raw.items()}
