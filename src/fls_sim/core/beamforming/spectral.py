"""Beamformers that work on the spectrum of every element instead of delayed samples."""

from __future__ import annotations

from typing import Callable

import numpy as np

from ..processing.matched_filter import Compressed
from ..progress import Check, never
from ..verify.theory import image_delays
from .rows import range_zones, zone_center


def is_even_line(positions_a: np.ndarray, tolerance: float = 0.01) -> bool:
    """True for evenly spaced elements on the y axis of the array frame."""
    y = np.sort(positions_a[:, 1])
    if y.size < 2 or np.ptp(y) == 0:
        return False
    d = np.ptp(y) / (y.size - 1)
    return bool(np.abs(np.diff(y) - d).max() <= tolerance * d and np.abs(positions_a[:, [0, 2]]).max() <= tolerance * d)


_BEAMS = 32            # beams that go back to time samples at once


def _sample(comp: Compressed, beams: np.ndarray, r: np.ndarray, c: float, check: Check) -> np.ndarray:
    """Beam spectra (frequencies, beams) as image columns (ranges, beams) at the two-way times 2 r / c."""
    out = np.empty((r.size, beams.shape[1]), np.complex64)
    for i in range(0, beams.shape[1], _BEAMS):
        check()
        out[:, i:i + _BEAMS] = _sample_some(comp, beams[:, i:i + _BEAMS], r, c)
    return out


def _sample_some(comp: Compressed, beams: np.ndarray, r: np.ndarray, c: float) -> np.ndarray:
    z, rate = Compressed(beams.T.astype(np.complex64), comp.offsets, comp.f_ref, comp.half_pulse).full()
    t = 2 * r / c
    x = t * rate
    n = np.clip(np.floor(x).astype(int), 0, z.shape[1] - 2)
    f = x - n
    v = np.where(x < z.shape[1] - 1, z[:, n] * (1 - f) + z[:, n + 1] * f, 0)
    return (v * np.exp(2j * np.pi * ((comp.f_ref * (t + comp.half_pulse)) % 1.0))).T


def far_field_fft(comp: Compressed, positions_a: np.ndarray, weights: np.ndarray, r: np.ndarray, u: np.ndarray, c: float, *,
                  wideband: bool, padding: int, check: Check = never) -> np.ndarray:
    """Plane-wave beams from a zero-padded spatial FFT of every frequency bin."""
    if not is_even_line(positions_a):
        raise ValueError("the FFT beamformer needs evenly spaced elements on a line")
    order = np.argsort(positions_a[:, 1])
    y = positions_a[order, 1]
    m, d, mid = y.size, np.ptp(y) / (y.size - 1), y.mean()
    n = 2 ** int(np.ceil(np.log2(padding * m)))
    spec = np.fft.fft(comp.spec[order] * weights[order, None], n, axis=0)                   # (n, F)
    f = comp.f_ref + comp.offsets if wideband else np.full(comp.offsets.size, comp.f_ref)
    k = np.outer(u, f) * d * n / c                                                          # wanted spatial bin
    low = np.floor(k).astype(int)
    part = k - low
    cols = np.arange(f.size)

    def at(bins: np.ndarray) -> np.ndarray:
        # Phase of the array center, which makes neighboring bins safe to interpolate.
        return spec[bins % n, cols] * np.exp(1j * np.pi * (m - 1) / n * bins)

    check()
    beams = at(low) * (1 - part) + at(low + 1) * part
    check()
    beams *= np.exp(-2j * np.pi * mid / c * np.outer(u, f))
    return _sample(comp, beams.T, r, c, check)


def subband(comp: Compressed, positions_a: np.ndarray, tx_a: np.ndarray, weights: np.ndarray, r: np.ndarray, u: np.ndarray,
            c: float, *, bands: int, zones: int, tick: Callable[[float], None] = lambda f: None,
            check: Check = never) -> np.ndarray:
    """Phase steering per subband with a separate focus in every range zone."""
    out = np.zeros((r.size, u.size), np.complex64)
    edges = range_zones(r[0], r[-1], zones)
    index = np.clip(np.searchsorted(edges, r, side="right") - 1, 0, zones - 1)
    pieces = np.array_split(np.arange(comp.offsets.size), min(bands, comp.offsets.size))
    for i in np.unique(index):
        tick(i / zones)
        focus = zone_center(edges[i], edges[i + 1])
        lag = image_delays(positions_a, tx_a, np.full(u.shape, focus), u, c) - 2 * focus / c     # (M, U)
        beams = np.empty((comp.offsets.size, u.size), np.complex64)
        for idx in pieces:
            check()
            f = comp.f_ref + comp.offsets[idx].mean()
            beams[idx] = comp.spec[:, idx].T @ (weights[:, None] * np.exp(2j * np.pi * f * lag)).astype(np.complex64)
        sel = index == i
        out[sel] = _sample(comp, beams, r[sel], c, check)
    return out


__all__ = ["far_field_fft", "is_even_line", "subband"]
