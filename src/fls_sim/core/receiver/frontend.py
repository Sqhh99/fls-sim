"""Hydrophone, bandpass filter, time-varying gain, ADC and IQ down-conversion."""

from __future__ import annotations

from pathlib import Path

import numpy as np
from scipy import signal

from ..config.models import AdcConfig, ReceiverConfig, TvgConfig
from ..progress import Check, never


def volts_per_upa(cfg: ReceiverConfig) -> float:
    return 10.0 ** ((cfg.sensitivity_db + cfg.fixed_gain_db) / 20.0)


def bandpass_sos(cfg: ReceiverConfig, fs: float) -> np.ndarray | None:
    if not cfg.bandpass_enabled:
        return None
    return signal.butter(cfg.bandpass_order, cfg.bandpass_hz, btype="bandpass", fs=fs, output="sos")


def bandpass_response(cfg: ReceiverConfig, fs: float, f_hz: np.ndarray) -> np.ndarray:
    """Complex response of the bandpass filter, 1 when it is off."""
    sos = bandpass_sos(cfg, fs)
    if sos is None:
        return np.ones(np.shape(f_hz), complex)
    return signal.sosfreqz(sos, worN=np.asarray(f_hz), fs=fs)[1]


def tvg_curve_db(cfg: TvgConfig, t_s: np.ndarray, c: float, alpha_db_per_m: float) -> np.ndarray:
    if not cfg.enabled:
        return np.zeros_like(t_s)
    if cfg.curve_csv:
        rows = []
        for line in Path(cfg.curve_csv).read_text(encoding="utf-8-sig").splitlines():
            try:
                rows.append([float(x) for x in line.split("#")[0].split(",")[:2]])
            except ValueError:
                continue
        table = np.array([r for r in rows if len(r) == 2])
        if table.ndim != 2 or len(table) < 2 or np.any(np.diff(table[:, 0]) <= 0):
            raise ValueError("the TVG curve needs at least two rows of increasing time (s) and gain (dB)")
        return np.interp(t_s, table[:, 0], table[:, 1])
    r = np.maximum(c * t_s / 2, 1e-3)
    g = cfg.offset_db + cfg.spreading * np.log10(r)
    if cfg.include_absorption:
        g = g + 2 * alpha_db_per_m * r
    return np.clip(g, cfg.min_gain_db, cfg.max_gain_db)


def quantize(v: np.ndarray, cfg: AdcConfig, peak: float | None = None) -> tuple[np.ndarray, float, int]:
    """ADC codes (int32), volts per LSB and the number of clipped samples.

    With the converter off, ``peak`` sets the scale. It is the largest magnitude in ``v`` unless ``v`` is only a part.
    """
    if not cfg.enabled:
        peak = (float(np.max(np.abs(v))) if peak is None else peak) or 1.0
        lsb = peak / (2**31 - 256)
        return np.round(v / lsb).astype(np.int32), lsb, 0
    lsb = 2.0 * cfg.full_scale_v / 2**cfg.bits
    lo, hi = -(2 ** (cfg.bits - 1)), 2 ** (cfg.bits - 1) - 1
    code = np.rint(v / lsb)
    clipped = int(np.count_nonzero((code < lo) | (code > hi)))
    return np.clip(code, lo, hi).astype(np.int32), lsb, clipped


def ddc_filter(fs: float, fs_iq: float) -> np.ndarray:
    """Linear-phase low-pass filter for decimation to ``fs_iq``: flat to 0.36 fs_iq, stop above 0.64 fs_iq."""
    d = int(round(fs / fs_iq))
    if d == 1:
        return np.array([1.0])
    taps, beta = signal.kaiserord(80.0, (0.28 * fs_iq) / (fs / 2))
    return signal.firwin(taps | 1, 0.5 * fs_iq, window=("kaiser", beta), fs=fs)


def down_convert(v: np.ndarray, f0: float, fs: float, fs_iq: float, *, scale: float = 1.0, check: Check = never) -> np.ndarray:
    """Complex baseband of ``scale * v`` with |iq| equal to the passband envelope. Filter delay is removed."""
    d = int(round(fs / fs_iq))
    h = ddc_filter(fs, fs_iq)
    n = v.shape[1]
    lo = 2.0 * np.exp(-2j * np.pi * ((f0 / fs * np.arange(n)) % 1.0))
    out = np.empty((v.shape[0], (n + d - 1) // d), np.complex64)
    half = (h.size - 1) // 2
    for m in range(v.shape[0]):
        check()
        x = np.concatenate([v[m] * np.float64(scale) * lo, np.zeros(half)])
        # Start at the filter center so that output sample 0 lines up with input sample 0.
        pad = (-half) % d
        y = signal.upfirdn(h, np.concatenate([np.zeros(pad), x]), up=1, down=d)
        start = (half + pad) // d
        out[m] = y[start:start + out.shape[1]]
    return out
