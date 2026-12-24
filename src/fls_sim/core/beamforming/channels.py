"""Algorithms that combine the focused elements of one image point.

Every function takes ``x`` (points, elements): element samples after the exact two-way delays, so an echo from the
image point has the same complex value in every element. Elements are in order along the array, and consecutive
points are consecutive ranges of one beam. An echo of amplitude A gives an output of magnitude A unless noted.
"""

from __future__ import annotations

import numpy as np

from ..progress import Check, never

_TINY = 1e-30


def _ratio(num: np.ndarray, den: np.ndarray) -> np.ndarray:
    """num / den, and 0 where there is no signal."""
    return np.divide(num, den, out=np.zeros_like(num), where=den > _TINY)


def power(x: np.ndarray) -> np.ndarray:
    return x.real**2 + x.imag**2


def moving_mean(a: np.ndarray, half: int) -> np.ndarray:
    """Mean over ``half`` neighbors on each side along the first axis; shorter at the ends."""
    if half == 0:
        return a
    n = a.shape[0]
    total, count = a.copy(), np.ones(n)
    for k in range(1, min(half, n - 1) + 1):
        total[k:] += a[:-k]
        total[:-k] += a[k:]
        count[k:] += 1
        count[:-k] += 1
    total /= count.reshape(-1, *[1] * (a.ndim - 1))
    return total


# --------------------------------------------------------------------------- weights from the coherence of the elements

def coherence_factor(x: np.ndarray) -> np.ndarray:
    """Coherent over total energy, 0..1 (Mallart and Fink 1994)."""
    return _ratio(power(x.sum(1)), x.shape[1] * power(x).sum(1))


def generalized_coherence_factor(x: np.ndarray, cutoff: int) -> np.ndarray:
    """Share of the energy at spatial frequencies -cutoff..cutoff across the elements (Li and Li 2003)."""
    m = x.shape[1]
    e = power(np.fft.fft(x, axis=1))
    if 2 * cutoff + 1 >= m:
        return np.where(e.sum(1) > _TINY, 1.0, 0.0)
    k = cutoff
    low = e[:, :k + 1].sum(1) + (e[:, m - k:].sum(1) if k else 0.0)
    return _ratio(low, e.sum(1))


def phase_coherence_factor(x: np.ndarray, sensitivity: float) -> np.ndarray:
    """1 minus the scatter of the phases relative to uniform phases, not below 0 (Camacho et al. 2009)."""
    phi = np.angle(x)
    other = np.where(phi > 0, phi - np.pi, phi + np.pi)       # avoids a false scatter where phases wrap
    spread = np.minimum(phi.std(1), other.std(1)) / (np.pi / np.sqrt(3))
    return np.where(power(x).sum(1) > _TINY, np.maximum(0.0, 1 - sensitivity * spread), 0.0)


def sign_coherence_factor(x: np.ndarray) -> np.ndarray:
    """Sign coherence (Camacho et al. 2009).

    The sign of a real signal changes along the carrier. It is taken here at the crest of the beam sum, which for
    complex samples is the sign of each element relative to the sum.
    """
    s = x.sum(1, keepdims=True)
    mean = np.where((x * s.conj()).real >= 0, 1.0, -1.0).mean(1)
    return np.where(power(x).sum(1) > _TINY, 1 - np.sqrt(np.maximum(0.0, 1 - mean**2)), 0.0)


def wiener_factor(x: np.ndarray, exponent: float) -> np.ndarray:
    """Scaled Wiener postfilter (Nilsen and Holm 2010) with a noise scale of M**exponent."""
    m = x.shape[1]
    s = x.mean(1)
    noise = power(x - s[:, None]).mean(1) / m
    signal = power(s)
    return _ratio(signal, signal + float(m) ** exponent * noise)


# --------------------------------------------------------------------------- nonlinear sums

def _root(x: np.ndarray, p: float) -> np.ndarray:
    """Amplitude to the power 1/p with the phase unchanged."""
    a = np.abs(x)
    return x * np.where(a > _TINY, np.maximum(a, _TINY) ** (1 / p - 1), 0.0)


def dmas(x: np.ndarray) -> np.ndarray:
    """Mean over all pairs of signed square roots of products (Matrone et al. 2015), in O(M) operations."""
    m = x.shape[1]
    s = _root(x, 2)
    return (s.sum(1) ** 2 - (s * s).sum(1)) / (m * (m - 1))


def dsdmas(x: np.ndarray) -> np.ndarray:
    """Double-stage DMAS (Mozaffarzadeh et al. 2018): DMAS over the partial sums s_i (s_i+1 + ... + s_M)."""
    m = x.shape[1]
    if m < 3:
        return dmas(x)                                          # a single partial sum has no pairs
    s = _root(x, 2)
    after = np.cumsum(s[:, ::-1], axis=1)[:, ::-1] - s          # sum over later elements
    t = _root((s * after)[:, :-1], 2)
    n = np.arange(m - 1, 0, -1.0)                               # partial sums of an ideal echo
    return (t.sum(1) ** 2 - (t * t).sum(1)) / (np.sqrt(n).sum() ** 2 - n.sum())


def pdas(x: np.ndarray, p: float) -> np.ndarray:
    """p-th root delay and sum (Polichetti et al. 2018)."""
    y = _root(x, p).mean(1)
    return y * np.abs(y) ** (p - 1)


def slsc(x: np.ndarray, max_lag: int, kernel: int, check: Check = never) -> np.ndarray:
    """Mean normalized correlation at lags 1..max_lag, not below 0 (Lediju et al. 2011). Between 0 and 1, not a level."""
    m = x.shape[1]
    lags = min(max_lag, m - 1)
    e = moving_mean(power(x), kernel)
    out = np.zeros(x.shape[0])
    for lag in range(1, lags + 1):
        check()
        c = moving_mean((x[:, :-lag] * x[:, lag:].conj()).real, kernel)
        out += _ratio(c, np.sqrt(e[:, :-lag] * e[:, lag:])).mean(1)
    return np.maximum(out / lags, 0.0)


def null_subtraction(x: np.ndarray, offset: float) -> np.ndarray:
    """Null subtraction imaging (Agarwal et al. 2019): magnitudes with offset weights minus the zero-mean beam."""
    m = x.shape[1]
    sign = np.sign(np.arange(m) - (m - 1) / 2)
    zero, flat = x @ sign / m, offset * x.mean(1)
    return ((np.abs(zero + flat) + np.abs(flat - zero)) / 2 - np.abs(zero)) / offset


# --------------------------------------------------------------------------- estimates from variances and fixed windows

def imap(x: np.ndarray, iterations: int, check: Check = never) -> np.ndarray:
    """Iterative maximum a posteriori beamformer (Chernyakova et al. 2019)."""
    m = x.shape[1]
    total = x.sum(1)
    y = total / m
    energy = power(x).mean(1)
    for _ in range(iterations):
        check()
        signal = power(y)
        noise = np.maximum(energy - 2 * (y.conj() * total).real / m + signal, 0.0)     # mean |x - y|^2
        y = total * _ratio(signal, noise + m * signal)
    return y


def adaptive_windows(m: int, steering: float) -> np.ndarray:
    """Windows (count, m) with unit gain in the look direction: 5 tapers, centered and steered to both sides."""
    from scipy.special import i0

    n = np.arange(m) - (m - 1) / 2
    u = 2 * n / m
    tapers = [np.ones(m)] + [i0(b * np.sqrt(1 - u * u)) for b in (1.5, 3.0, 4.5, 6.0)]       # Kaiser windows
    out = []
    for w in tapers:
        for shift in (0.0,) if steering == 0 else (0.0, -steering, steering):
            v = w * np.exp(2j * np.pi * shift * n / m)
            out.append(v / v.sum())
    return np.array(out)


def low_complexity_adaptive(x: np.ndarray, steering: float) -> np.ndarray:
    """The window with the least output power at every point (Synnevaag et al. 2011)."""
    y = x @ adaptive_windows(x.shape[1], steering).T
    return np.take_along_axis(y, np.argmin(power(y), axis=1)[:, None], 1)[:, 0]
