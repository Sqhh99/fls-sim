"""From raw element data back to calibrated pressure, then pulse compression."""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
import scipy.fft as sfft
from scipy.signal import CZT

from ..progress import Check, never
from ..receiver.frontend import bandpass_response, ddc_filter, volts_per_upa
from ..results import PingResult
from ..verify.theory import spectral_window
from ..waveform import Pulse


@dataclass(frozen=True)
class Compressed:
    """Matched-filter output as a spectrum around ``f_ref``.

    An echo of peak pressure A arriving at tau gives a peak of A exp(-j 2 pi f_ref (tau + Tp/2))
    at time tau, so levels stay in uPa and true delays are kept across the band.
    """

    spec: np.ndarray       # (M, F) complex64
    offsets: np.ndarray    # (F,) Hz around f_ref
    f_ref: float
    half_pulse: float      # Tp / 2, s

    def window(self, t_start: float, rate: float, count: int) -> np.ndarray:
        """Exact samples (M, count) at t_start + i / rate, by a chirp-z transform."""
        t0 = t_start + self.half_pulse
        df = float(self.offsets[1] - self.offsets[0])
        n = self.offsets.size
        zoom = CZT(n, count, w=np.exp(2j * np.pi * df / rate), a=np.exp(-2j * np.pi * df * t0))
        t = t0 + np.arange(count) / rate
        return (zoom(self.spec, axis=1) * np.exp(2j * np.pi * self.offsets[0] * t)).astype(np.complex64)

    def full(self, oversample: float = 16.0) -> tuple[np.ndarray, float]:
        """Whole record at a uniform rate: samples (M, N) from t = 0 and the rate in Hz."""
        df = float(self.offsets[1] - self.offsets[0])
        k = np.rint(self.offsets / df).astype(int)
        n = sfft.next_fast_len(int(math.ceil(oversample * 0.5 * (self.offsets[-1] - self.offsets[0]) / df)))
        buf = np.zeros((self.spec.shape[0], n), np.complex64)
        buf[:, k % n] = self.spec * np.exp(2j * np.pi * self.offsets * self.half_pulse).astype(np.complex64)
        z = sfft.ifft(buf, axis=1, workers=-1, overwrite_x=True)
        z *= n
        return z, n * df


def pressure_spectrum(ping: PingResult, cfg, source: str = "adc", check: Check = never) -> tuple[np.ndarray, np.ndarray, float]:
    """Analytic pressure spectrum (M, F) in uPa s near the pulse band, offsets and reference frequency.

    Undoes the TVG, the bandpass filter and the hydrophone sensitivity, all of which are known.
    """
    pulse = Pulse.from_config(cfg.waveform)
    half = 0.5 * pulse.bandwidth + max(0.15 * pulse.bandwidth, 12.0 / pulse.duration)
    gain = 10.0 ** (-ping.tvg_db / 20.0)
    if source == "adc":
        fs = ping.fs
        half = min(half, 0.95 * pulse.f0, 0.98 * (fs / 2 - pulse.f0))
        n = sfft.next_fast_len(ping.num_samples + int(math.ceil(2 * pulse.duration * fs)), real=True)
        k_ref = int(round(pulse.f0 * n / fs))
        k = np.arange(-int(half * n / fs), int(half * n / fs) + 1)
        offsets, f_ref = k * fs / n, k_ref * fs / n
        out = np.empty((ping.num_elements, k.size), np.complex64)
        for i in range(0, ping.num_elements, 16):
            check()
            v = ping.volts(slice(i, i + 16)) * gain
            out[i:i + 16] = sfft.rfft(v, n, axis=1, workers=-1)[:, k_ref + k] * (2 / fs)
        chain = bandpass_response(cfg.receiver, fs, f_ref + offsets)
    elif source == "iq":
        if ping.iq is None:
            raise ValueError("this ping has no IQ data")
        fs, d = ping.fs_iq, int(round(ping.fs / ping.fs_iq))
        half = min(half, 0.36 * fs)
        n = sfft.next_fast_len(ping.iq.shape[1] + int(math.ceil(2 * pulse.duration * fs)))
        k = np.arange(-int(half * n / fs), int(half * n / fs) + 1)
        offsets, f_ref = k * fs / n, cfg.waveform.center_frequency_hz
        out = np.empty((ping.num_elements, k.size), np.complex64)
        for i in range(0, ping.num_elements, 16):
            check()
            v = ping.iq[i:i + 16] * gain[::d]
            out[i:i + 16] = sfft.fft(v, n, axis=1, workers=-1)[:, k % n] / fs
        h = ddc_filter(ping.fs, fs)
        taps = np.arange(h.size) - (h.size - 1) / 2
        chain = bandpass_response(cfg.receiver, ping.fs, f_ref + offsets) * (
            np.cos(2 * np.pi * np.outer(offsets / ping.fs, taps)) @ h)
    else:
        raise ValueError(f"unknown source {source!r}")
    keep = np.abs(chain) > 0.05
    out *= np.where(keep, 1 / np.where(keep, chain, 1), 0).astype(np.complex64) / np.float32(volts_per_upa(cfg.receiver))
    return out, offsets, f_ref


def compress(ping: PingResult, cfg, source: str = "adc", check: Check = never) -> Compressed:
    """Matched filter normalized to unit gain for the transmitted pulse."""
    pulse = Pulse.from_config(cfg.waveform)
    y, offsets, f_ref = pressure_spectrum(ping, cfg, source, check)
    df = offsets[1] - offsets[0]
    ref = pulse.spectrum(f_ref + offsets)
    win = spectral_window(cfg.imaging, pulse, f_ref + offsets)
    norm = np.sum(np.abs(ref) ** 2 * win) * df
    y *= (np.conj(ref) * win * df / norm).astype(np.complex64)
    return Compressed(y, offsets, f_ref, pulse.duration / 2)
