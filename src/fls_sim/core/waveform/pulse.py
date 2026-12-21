"""LFM, HFM and CW pulses.

A pulse is the analytic signal s(x) = a(x) exp(j phi(x)) for 0 <= x <= Tp with peak
amplitude 1. A Doppler-scaled echo is s(eta (t - tau)); nothing is approximated by a
carrier phase shift.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

import numpy as np

from ..config.models import WaveformConfig

KIND_CODES = {"lfm": 0, "hfm": 1, "cw": 2}


@lru_cache(maxsize=64)
def _gauss_legendre(n: int) -> tuple[np.ndarray, np.ndarray]:
    return np.polynomial.legendre.leggauss(n)


@dataclass(frozen=True)
class Pulse:
    kind: str
    f_start: float
    f_stop: float
    f0: float
    duration: float
    taper: float

    @classmethod
    def from_config(cls, cfg: WaveformConfig) -> "Pulse":
        half = 0.0 if cfg.kind == "cw" else cfg.bandwidth_hz / 2
        lo, hi = cfg.center_frequency_hz - half, cfg.center_frequency_hz + half
        if cfg.sweep == "down":
            lo, hi = hi, lo
        return cls(cfg.kind, lo, hi, cfg.center_frequency_hz, cfg.duration_s, cfg.taper)

    @property
    def code(self) -> int:
        return KIND_CODES[self.kind]

    @property
    def bandwidth(self) -> float:
        return abs(self.f_stop - self.f_start)

    @property
    def effective_bandwidth(self) -> float:
        return self.bandwidth if self.kind != "cw" else 1.0 / self.duration

    @property
    def energy(self) -> float:
        """Integral of a(x)^2, s. Equals Tp for an untapered pulse and (1 - 5/8 taper) Tp for Tukey."""
        return self.duration * (1.0 - 0.625 * self.taper)

    def envelope(self, x) -> np.ndarray:
        x = np.asarray(x, dtype=float)
        tp = self.duration
        a = ((x >= 0) & (x <= tp)).astype(float)
        ramp = 0.5 * self.taper * tp
        if ramp > 0:
            edge = np.minimum(x, tp - x)
            a = np.where((edge >= 0) & (edge < ramp), 0.5 * (1 - np.cos(np.pi * np.clip(edge, 0, ramp) / ramp)), a)
        return a

    def envelope_slope(self, x) -> np.ndarray:
        """Derivative of the envelope inside the tapers, 1/s. The steps of an untapered pulse are left out."""
        x = np.asarray(x, dtype=float)
        ramp = 0.5 * self.taper * self.duration
        if ramp <= 0:
            return np.zeros_like(x)
        edge = np.minimum(x, self.duration - x)
        slope = 0.5 * np.pi / ramp * np.sin(np.pi * np.clip(edge, 0, ramp) / ramp)
        return np.where((edge >= 0) & (edge < ramp), np.where(x < self.duration / 2, slope, -slope), 0.0)

    def phase(self, x) -> np.ndarray:
        """Phase in rad, zero at the pulse start."""
        x = np.asarray(x, dtype=float)
        if self.kind == "cw":
            return 2 * np.pi * self.f0 * x
        if self.kind == "lfm":
            k = (self.f_stop - self.f_start) / self.duration
            return 2 * np.pi * (self.f_start * x + 0.5 * k * x * x)
        kappa = (1 / self.f_stop - 1 / self.f_start) / self.duration
        return 2 * np.pi / kappa * np.log1p(kappa * self.f_start * x)

    def frequency(self, x) -> np.ndarray:
        """Instantaneous frequency in Hz."""
        x = np.asarray(x, dtype=float)
        if self.kind == "cw":
            return np.full_like(x, self.f0)
        if self.kind == "lfm":
            return self.f_start + (self.f_stop - self.f_start) / self.duration * x
        return 1.0 / (1 / self.f_start + (1 / self.f_stop - 1 / self.f_start) * x / self.duration)

    def analytic(self, x) -> np.ndarray:
        x = np.asarray(x, dtype=float)
        return self.envelope(x) * np.exp(1j * self.phase(np.clip(x, 0.0, self.duration)))

    def half_band(self, sample_rate: float) -> float:
        """Half-width of the synthesis band around f0, wide enough for the pulse edges."""
        want = self.bandwidth / 2 + max(0.75 * self.bandwidth, 40.0 / self.duration)
        return min(want, 0.95 * self.f0, 0.98 * (sample_rate / 2 - self.f0))

    def _quadrature(self, span_hz: float) -> tuple[np.ndarray, np.ndarray]:
        """Gauss-Legendre nodes on [0, Tp], split where the taper starts and ends."""
        tp, ramp = self.duration, 0.5 * self.taper * self.duration
        edges = [0.0, tp] if ramp == 0 else ([0.0, ramp, tp - ramp, tp] if ramp < tp / 2 else [0.0, tp / 2, tp])
        xs, ws = [], []
        for a, b in zip(edges[:-1], edges[1:]):
            n = int(4.0 * span_hz * (b - a)) + 60
            g, w = _gauss_legendre(n)
            xs.append(0.5 * (b - a) * g + 0.5 * (a + b))
            ws.append(0.5 * (b - a) * w)
        return np.concatenate(xs), np.concatenate(ws)

    def spectrum(self, f_hz, eta: float = 1.0) -> np.ndarray:
        """Exact spectrum of s(eta t' + Tp/2), with time t' measured from mid-pulse."""
        f = np.atleast_1d(np.asarray(f_hz, dtype=float))
        f_lo, f_hi = min(self.f_start, self.f_stop) * eta, max(self.f_start, self.f_stop) * eta
        span = max(f.max() - f_lo, f_hi - f.min(), f_hi - f_lo, 1.0 / self.duration)
        x, w = self._quadrature(span)
        t = (x - self.duration / 2) / eta
        f_mid = 0.5 * (f.min() + f.max())
        g = self.envelope(x) * w / eta * np.exp(1j * (self.phase(x) - 2 * np.pi * f_mid * t))
        out = np.empty(f.size, complex)
        step = max(1, 2_000_000 // x.size)
        for i in range(0, f.size, step):
            out[i:i + step] = np.exp(-2j * np.pi * np.outer(f[i:i + step] - f_mid, t)) @ g
        return out

    def doppler_response(self, eta: float, sample: int = 4001) -> tuple[float, float]:
        """Matched-filter peak shift (s) and peak loss (dB) for an echo scaled by ``eta``.

        The shift is measured from the true arrival of the pulse start and comes from the exact
        ambiguity function, so it holds for every pulse type and taper.
        """
        if eta == 1.0:
            return 0.0, 0.0
        half = self.half_band(1e12)
        f = np.linspace(self.f0 - half, self.f0 + half, sample)
        ref, echo = self.spectrum(f), self.spectrum(f, eta)
        cross = echo * np.conj(ref)
        # Pulse start to mid-pulse: Tp/2 for the replica, Tp/(2 eta) for the echo.
        lag0 = self.duration / 2 * (1 / eta - 1)
        width = max(4.0 / self.effective_bandwidth, 3 * abs(eta - 1) * self.f0 * self.duration / self.effective_bandwidth)
        width = min(width, self.duration)
        df = f[1] - f[0]
        for n in (801, 201, 201):
            lags = np.linspace(lag0 - width, lag0 + width, n)
            amb = np.abs(np.exp(2j * np.pi * np.outer(lags - lag0, f - self.f0)) @ cross) * df
            lag0_new = lags[int(np.argmax(amb))]
            cross = cross * np.exp(2j * np.pi * (f - self.f0) * (lag0_new - lag0))
            lag0, width = lag0_new, 4 * width / (n - 1)
        peak = amb.max() / (np.sum(np.abs(ref) ** 2) * df)
        return float(lag0), float(20 * np.log10(peak))
