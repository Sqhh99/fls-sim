"""Adaptive and subspace methods on the focused elements of one beam.

After focusing, the steering vector of the image point is a vector of ones for every subarray. Subarray smoothing,
forward-backward averaging and range averaging restore the rank that one ping cannot provide.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from ..progress import Check, never
from .channels import moving_mean, power

# Largest batch of covariance matrices of one thread. The working copies take about four times as much. Smaller batches
# save little more memory and are slower, because the threads then wait for the interpreter.
_MATRIX_BYTES = 12e6
_EIG_BATCH = 64         # matrices decomposed between two checks for a cancel, by far the slowest step
_NULL_FLOOR = 1e-6      # limits the MUSIC peak to 60 dB


@dataclass(frozen=True)
class CovarianceSettings:
    channels: int = 64
    subarray_fraction: float = 0.5
    range_average: int = 1
    forward_backward: bool = True


def group_channels(x: np.ndarray, most: int) -> np.ndarray:
    """Average neighboring focused elements until at most ``most`` channels remain. The last group may be smaller."""
    m = x.shape[1]
    g = -(-m // most)
    if g == 1:
        return x
    start = np.arange(0, m, g)
    return np.add.reduceat(x, start, axis=1) / np.diff(np.append(start, m))


def subarray_length(m: int, fraction: float) -> int:
    return int(np.clip(np.floor(fraction * m + 0.5), 2, m)) if m > 1 else 1


def smoothed_covariance(x: np.ndarray, length: int, forward_backward: bool = True, check: Check = never) -> np.ndarray:
    """Covariance (points, L, L) averaged over all subarrays of ``length`` elements, R = E[x x^H]."""
    p, m = x.shape
    n = m - length + 1
    r = np.empty((p, length * length), complex)
    for k in range(length):
        check()
        # Entries on diagonal k are moving sums of x_i conj(x_i+k).
        c = np.cumsum(x[:, :m - k] * x[:, k:].conj(), axis=1)
        d = c[:, n - 1:].copy()
        d[:, 1:] -= c[:, :length - k - 1]
        r[:, k:(length - k) * length:length + 1] = d / n
        if k:
            r[:, k * length::length + 1] = d.conj() / n
    r = r.reshape(p, length, length)
    if forward_backward:
        other = r[:, ::-1, ::-1].conj()
        r += other
        r *= 0.5
    return r


def subarray_mean(x: np.ndarray, length: int) -> np.ndarray:
    """Mean snapshot (points, L) of all subarrays."""
    n = x.shape[1] - length + 1
    c = np.cumsum(x, axis=1, dtype=complex)
    g = c[:, n - 1:].copy()
    g[:, 1:] -= c[:, :length - 1]
    return g / n


def _load(r: np.ndarray, loading: float) -> np.ndarray:
    """Add loading * mean channel power to the diagonal. Points without signal get a unit matrix."""
    length = r.shape[1]
    mean = np.einsum("pii->p", r).real / length
    r = r.copy()
    r.reshape(r.shape[0], -1)[:, ::length + 1] += np.where(mean > 0, loading * mean, 1.0)[:, None]
    return r


def _eigh(r: np.ndarray, check: Check) -> tuple[np.ndarray, np.ndarray]:
    """``np.linalg.eigh`` with a check for a cancel every few matrices."""
    val, vec = np.empty(r.shape[:2]), np.empty_like(r)
    for i in range(0, r.shape[0], _EIG_BATCH):
        check()
        val[i:i + _EIG_BATCH], vec[i:i + _EIG_BATCH] = np.linalg.eigh(r[i:i + _EIG_BATCH])
    return val, vec


def _capon_weights(r: np.ndarray) -> np.ndarray:
    v = np.linalg.solve(r, np.ones((*r.shape[:2], 1)))[..., 0]
    return v / v.sum(1, keepdims=True).real


def mvdr(g: np.ndarray, r: np.ndarray, loading: float) -> np.ndarray:
    """w = R^-1 1 / (1' R^-1 1) applied to the mean subarray (Synnevaag et al. 2007)."""
    return np.einsum("pi,pi->p", _capon_weights(_load(r, loading)).conj(), g)


def apes(g: np.ndarray, r: np.ndarray, echo: np.ndarray, loading: float) -> np.ndarray:
    """MVDR on the covariance without the echo itself (Li and Stoica 1996). ``echo`` is the averaged g g^H.

    The loading is relative to the full covariance. What remains without the echo can be close to zero.
    """
    return np.einsum("pi,pi->p", _capon_weights(_load(r, loading) - echo).conj(), g)


def echo_covariance(g: np.ndarray, forward_backward: bool) -> np.ndarray:
    e = g[:, :, None] * g[:, None, :].conj()
    return 0.5 * (e + e[:, ::-1, ::-1].conj()) if forward_backward else e


def esbmv(g: np.ndarray, r: np.ndarray, loading: float, threshold: float, check: Check = never) -> np.ndarray:
    """MVDR weights projected on eigenvectors above ``threshold`` times the largest (Asl and Mahloojifar 2010)."""
    val, vec = _eigh(_load(r, loading), check)
    one = vec.sum(1).conj()                              # u_k^H 1
    norm = np.sum(power(one) / val, axis=1, keepdims=True)
    w = np.where(val >= threshold * val[:, -1:], one / val, 0.0) / norm
    return np.sum(w.conj() * np.einsum("pik,pi->pk", vec.conj(), g), axis=1)


def robust_capon(g: np.ndarray, r: np.ndarray, uncertainty: float, steps: int = 30, check: Check = never) -> np.ndarray:
    """Robust Capon beamformer (Li, Stoica and Wang 2003) with |a - 1|^2 <= uncertainty * L.

    The Lagrange multiplier solves sum |z_k|^2 / (1 + mu val_k)^2 = uncertainty * L. The left side is convex and
    falling, so Newton steps from below never overshoot.
    """
    length = r.shape[1]
    val, vec = _eigh(r, check)
    val = np.maximum(val, 0.0)
    top = val[:, -1:]
    live = top[:, 0] > 0
    val = np.where(top > 0, val / np.where(top > 0, top, 1), 1.0)
    z = vec.sum(1).conj()
    z2 = power(z)
    eps = uncertainty * length
    mu = np.full((r.shape[0], 1), (np.sqrt(length) - np.sqrt(eps)) / np.sqrt(eps))
    for _ in range(steps):
        d = 1 + mu * val
        f = np.sum(z2 / d**2, axis=1, keepdims=True) - eps
        slope = -2 * np.sum(z2 * val / d**3, axis=1, keepdims=True)
        mu = mu - f / np.minimum(slope, -1e-300)
    a = z * (mu * val / (1 + mu * val))                  # corrected steering vector in eigen coordinates
    v = z / (1 + mu * val)                               # proportional to R^-1 a
    scale = np.sqrt(np.sum(power(a), axis=1) / length)   # the corrected vector keeps the norm of the assumed one
    w = v * (scale / np.sum((a.conj() * v).real, axis=1))[:, None]
    return np.where(live, np.sum(w.conj() * np.einsum("pik,pi->pk", vec.conj(), g), axis=1), 0.0)


def music(r: np.ndarray, sources: int, check: Check = never) -> np.ndarray:
    """Square root of the MUSIC pseudospectrum L / |noise part of 1|^2 (Schmidt 1986). 1 means no echo."""
    length = r.shape[1]
    _, vec = _eigh(r, check)
    noise = power(vec[:, :, :length - min(sources, length - 1)].sum(1)).sum(1) / length
    return np.sqrt(1 / np.maximum(noise, _NULL_FLOOR))


def esprit(g: np.ndarray, r: np.ndarray, sources: int, check: Check = never) -> tuple[np.ndarray, np.ndarray]:
    """Phase steps per channel (points, sources) and complex amplitudes of the echoes (Roy and Kailath 1989)."""
    length = r.shape[1]
    d = min(sources, length - 1)
    _, vec = _eigh(r, check)
    es = vec[:, :, -d:]
    a, b = es[:, :-1], es[:, 1:]
    ah = a.conj().transpose(0, 2, 1)
    step = np.angle(np.linalg.eigvals(np.linalg.solve(ah @ a + 1e-12 * np.eye(d), ah @ b)))
    n = np.arange(length) - (length - 1) / 2
    v = np.exp(1j * step[:, None, :] * n[:, None])       # (points, L, sources)
    vh = v.conj().transpose(0, 2, 1)
    amp = np.linalg.solve(vh @ v + 1e-6 * length * np.eye(d), vh @ g[:, :, None])[..., 0]
    return step, amp


def beam(x: np.ndarray, method: str, cfg, cell_phase: float, check: Check = never) -> np.ndarray:
    """One beam (points,) with the settings of a :class:`BeamformerConfig`.

    ``cell_phase`` is the phase step per element between two neighboring beams; ESPRIT keeps echoes inside half of it.
    ``check`` is called several times for every batch of points and raises to cancel.
    """
    grouped = -(-x.shape[1] // cfg.adaptive_channels)
    x = group_channels(x, cfg.adaptive_channels)
    length = subarray_length(x.shape[1], cfg.subarray_fraction)
    half, fb = cfg.range_average, cfg.forward_backward
    out = np.empty(x.shape[0], complex)
    block = int(np.clip(_MATRIX_BYTES / (16 * length * length), 16, 1024))
    for i in range(0, x.shape[0], block):
        check()
        lo, hi = max(0, i - half), min(x.shape[0], i + block + half)
        part = x[lo:hi].astype(complex)
        keep = slice(i - lo, min(i + block, x.shape[0]) - lo)
        r = moving_mean(smoothed_covariance(part, length, fb, check), half)[keep]        # by far the largest array here
        check()
        means = subarray_mean(part, length)
        g = means[keep]
        if method == "mvdr":
            y = mvdr(g, r, cfg.diagonal_loading)
        elif method == "apes":
            y = apes(g, r, moving_mean(echo_covariance(means, fb), half)[keep], cfg.diagonal_loading)
        elif method == "rcb":
            y = robust_capon(g, r, cfg.rcb_uncertainty, check=check)
        elif method == "esbmv":
            y = esbmv(g, r, cfg.diagonal_loading, cfg.esb_threshold, check)
        elif method == "music":
            y = np.where(np.einsum("pii->p", r).real > 0, music(r, cfg.subspace_sources, check), 1.0)
        elif method == "esprit":
            step, amp = esprit(g, r, cfg.subspace_sources, check)
            inside = np.abs(step) <= 0.55 * cell_phase * grouped
            y = np.sum(np.where(inside, amp, 0), axis=1)
        else:
            raise ValueError(f"unknown method {method!r}")
        out[i:i + block] = y
    return out
