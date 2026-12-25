"""Model-based methods that treat one range row of the beam image at a time.

A unit echo at beam l gives the complex value G[k, l] at beam k, so a row of beams is b = G s + noise. G contains the
exact spherical delays, the pulse spectrum and the element weights, which makes the model right for wideband pulses
too. Echoes from other ranges are not in the model and act as noise.

Every function takes ``b`` (beams, rows) and returns an array of the same shape. ``check`` is called in every iteration
and raises to cancel.
"""

from __future__ import annotations

import math

import numpy as np

from ..progress import Check, never
from ..verify.theory import image_delays, spectral_window
from .channels import power

_TINY = 1e-300
_MATRIX_BYTES = 2e6        # largest batch of matrices of one thread; larger ones are not faster
_SOLVE_BATCH = 8           # range rows solved between two checks for a cancel


def range_zones(r_min: float, r_max: float, count: int) -> np.ndarray:
    """Edges of ``count`` zones, evenly spaced in 1/r because focus errors grow with 1/r."""
    return 1 / np.linspace(1 / max(r_min, 1e-3), 1 / max(r_max, 1e-3), count + 1)


def zone_center(lo: float, hi: float) -> float:
    return 2 / (1 / lo + 1 / hi)


def model_zones(setup, r_min: float, r_max: float) -> int:
    """Zones that keep the phase error of the response below about a quarter radian at the ends of the array."""
    y = np.abs(setup.array.positions_a[:, 1]).max()
    phase = math.pi * y * y / setup.plan.wavelength * (1 / max(r_min, 1e-3) - 1 / max(r_max, 1e-3))
    return int(np.clip(math.ceil(2 * phase), 1, 48))


def beam_response(setup, r: float, u: np.ndarray, weights: np.ndarray, check: Check = never) -> np.ndarray:
    """G (beams, beams): value of beam k for a unit echo in the direction of beam l at range r."""
    pos, pulse = setup.array.positions_a, setup.plan.pulse
    tau = image_delays(pos, setup.tx_a, np.full(u.shape, r), u, setup.medium.c)          # (M, K)
    half = pulse.bandwidth / 2 + (4.0 if pulse.kind == "cw" else 1.0) / pulse.duration
    spread = float(np.ptp(tau, axis=1).max()) * 2
    f = np.linspace(pulse.f0 - half, pulse.f0 + half, 24 + 2 * int(math.ceil(2 * half * spread)))
    q = np.abs(pulse.spectrum(f)) ** 2 * spectral_window(setup.cfg.imaging, pulse, f)
    g = np.zeros((u.size, u.size), complex)
    for fi, qi in zip(f, q / q.sum()):
        check()
        e = np.exp(2j * np.pi * fi * tau)
        g += (e.T * (qi * weights)) @ e.conj()
    return g


# --------------------------------------------------------------------------- deconvolution

def richardson_lucy(p: np.ndarray, response: np.ndarray, iterations: int, check: Check = never) -> np.ndarray:
    """Non-negative deconvolution of beam powers ``p`` with ``response`` = |G|^2 (Richardson 1972, Lucy 1974).

    A fully resolved echo gets its own power. Every step keeps sum(column * result) equal to the total power of a
    row of ``p``, where ``column`` is the sum of the response over the beams.
    """
    column = response.sum(0)[:, None]
    k = response / column.T
    q = p.copy()
    for _ in range(iterations):
        check()
        q = q * (k.T @ (p / np.maximum(k @ q, _TINY)))
    return q / column


def clean(b: np.ndarray, g: np.ndarray, iterations: int, gain: float, restore: np.ndarray | None,
          check: Check = never) -> np.ndarray:
    """Coherent CLEAN (Hoegbom 1974). ``restore`` (beams, beams) is the clean beam; None keeps bare components."""
    left, comp = b.astype(complex), np.zeros(b.shape, complex)
    rows = np.arange(b.shape[1])
    for _ in range(iterations):
        check()
        k = np.argmax(power(left), axis=0)
        a = gain * left[k, rows]
        comp[k, rows] += a
        left -= g[:, k] * a
    return (comp if restore is None else restore @ comp) + left


def clean_beam(u: np.ndarray, width: float) -> np.ndarray:
    """Gaussian clean beam with full width ``width`` (in sine of bearing) at half amplitude."""
    return np.exp(-4 * np.log(2) * ((u[:, None] - u[None]) / width) ** 2)


# --------------------------------------------------------------------------- sparse reconstruction

def whitening(g: np.ndarray, tolerance: float = 0.1) -> tuple[np.ndarray, np.ndarray]:
    """T and A = T G such that T b = A s + white noise, for noise that is independent between the elements.

    Beams overlap, so their noise has the covariance G. Directions of G with little signal belong to echoes just
    outside the sector. They are dropped, because fitting them puts strong false echoes on the outermost beams.
    """
    val, vec = np.linalg.eigh(g)
    keep = val > tolerance * val[-1]
    root, vh = np.sqrt(val[keep])[:, None], vec[:, keep].conj().T
    return vh / root, vh * root


def _solve_model(a: np.ndarray, y: np.ndarray, p: np.ndarray, noise: np.ndarray, check: Check):
    """For R = A diag(p) A^H + diag(noise) and every row: a_k^H R^-1 y, a_k^H R^-1 a_k, R^-1 y and diag(R^-1)."""
    step = max(1, min(_SOLVE_BATCH, int(_MATRIX_BYTES / (16 * a.size))))
    parts = []
    for i in range(0, y.shape[1], step):
        check()
        parts.append(_solve_rows(a, y[:, i:i + step], p[:, i:i + step], noise[:, i:i + step]))
    return tuple(np.concatenate(q, axis=1) for q in zip(*parts))


def _solve_rows(a: np.ndarray, y: np.ndarray, p: np.ndarray, noise: np.ndarray):
    r = np.matmul(a[None] * p.T[:, None, :], a.conj().T)
    i = np.arange(a.shape[0])
    r[:, i, i] += noise.T
    inv = np.linalg.inv(r)
    ry = np.matmul(inv, y.T[:, :, None])[..., 0].T                               # (n, rows)
    den = np.einsum("nk,pnk->kp", a.conj(), np.matmul(inv, a)).real
    return a.conj().T @ ry, np.maximum(den, _TINY), ry, inv[:, i, i].real.T


def _floor(y: np.ndarray) -> np.ndarray:
    """Least noise power per row: 90 dB below the data, or 1 for a row without data."""
    level = power(y).mean(0)
    return np.where(level > 0, 1e-9 * level, 1.0)


def iaa(b: np.ndarray, g: np.ndarray, iterations: int, check: Check = never) -> np.ndarray:
    """Iterative adaptive approach with estimated noise, IAA-APES-R (Yardibi et al. 2010, Roberts et al. 2010)."""
    t, a = whitening(g)
    y = t @ b
    s = b.astype(complex)
    floor = _floor(y)
    noise = np.broadcast_to(1e-2 * power(y).mean(0) + floor, y.shape)
    for _ in range(iterations):
        num, den, ry, diag = _solve_model(a, y, power(s), noise, check)
        s = num / den
        noise = np.broadcast_to(np.mean(power(ry / diag), axis=0) + floor, y.shape)
    return s


def sbl(b: np.ndarray, g: np.ndarray, iterations: int, noise_db: float, check: Check = never) -> np.ndarray:
    """Sparse Bayesian learning with a fixed noise power (Tipping 2001; fixed-point rule of Gerstoft et al. 2016)."""
    t, a = whitening(g)
    y = t @ b
    level = power(y).mean(0)
    noise = np.broadcast_to(10 ** (noise_db / 10) * level + _floor(y), y.shape)
    gamma = power(b)
    for _ in range(iterations):
        num, den, _, _ = _solve_model(a, y, gamma, noise, check)
        gamma = gamma * power(num) / den
    num, _, _, _ = _solve_model(a, y, gamma, noise, check)
    return gamma * num                                                          # posterior mean


def l1(b: np.ndarray, g: np.ndarray, weight: float, iterations: int, check: Check = never) -> np.ndarray:
    """min 1/2 |T b - A s|^2 + lambda |s|_1 by FISTA (Beck and Teboulle 2009), lambda = weight * max |b| per row.

    With whitened data the gradient is G s - b, so no factorization is needed.
    """
    top = float(np.linalg.eigvalsh(g)[-1])
    lam = weight * np.abs(b).max(0) / top
    s = np.zeros(b.shape, complex)
    z, t = s, 1.0
    for _ in range(iterations):
        check()
        v = z - (g @ z - b) / top
        a = np.abs(v)
        new = v * np.where(a > lam, 1 - lam / np.maximum(a, _TINY), 0.0)
        t_new = (1 + math.sqrt(1 + 4 * t * t)) / 2
        z = new + (t - 1) / t_new * (new - s)
        s, t = new, t_new
    return s


def omp(b: np.ndarray, g: np.ndarray, sources: int, check: Check = never) -> np.ndarray:
    """Orthogonal matching pursuit (Pati et al. 1993)."""
    beams, rows = b.shape
    n = min(sources, beams)
    at = np.arange(rows)
    picked = np.zeros((rows, 0), int)
    left, taken = b.astype(complex), np.zeros(b.shape, bool)
    amp = np.zeros((rows, 0), complex)
    for _ in range(n):
        check()
        k = np.argmax(np.where(taken, -1.0, power(left)), axis=0)
        taken[k, at] = True
        picked = np.concatenate([picked, k[:, None]], axis=1)
        sub = g[picked[:, :, None], picked[:, None, :]] + 1e-6 * np.eye(picked.shape[1])
        amp = np.linalg.solve(sub, np.take_along_axis(b.T, picked, 1)[..., None])[..., 0]
        left = b - np.einsum("kpd,pd->kp", g[:, picked], amp)
    out = np.zeros(b.shape, complex)
    out[picked, at[:, None]] = amp
    return out
