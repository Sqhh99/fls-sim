"""Band-limited Gaussian noise with a chosen spectrum and element coherence."""

from __future__ import annotations

from typing import Callable

import numpy as np

from ..config.models import NoiseFieldConfig
from ..physics.sonar_equation import db_to_pow
from ..progress import Check, never

COHERENCE_BANDS = 32


def coherence_matrix(cfg: NoiseFieldConfig, positions_m: np.ndarray, f_hz: float, c: float) -> np.ndarray:
    """Element coherence at one frequency, including the uncorrelated share."""
    m = positions_m.shape[0]
    if cfg.coherence == "white":
        return np.eye(m)
    if cfg.coherence == "isotropic":
        dist = np.linalg.norm(positions_m[:, None] - positions_m[None], axis=-1)
        gamma = np.sinc(2 * f_hz * dist / c)
    else:
        gamma = np.loadtxt(cfg.custom_csv, delimiter=",", ndmin=2)
        if gamma.shape != (m, m) or not np.allclose(gamma, gamma.T, atol=1e-9):
            raise ValueError(f"custom coherence must be a symmetric {m} x {m} matrix")
        if not np.allclose(np.diag(gamma), 1.0, atol=1e-6):
            raise ValueError("custom coherence must have ones on the diagonal")
    return cfg.correlated_fraction * gamma + (1 - cfg.correlated_fraction) * np.eye(m)


def matrix_root(gamma: np.ndarray) -> np.ndarray:
    """A with A A^T = gamma. Eigenvalues lost to rounding are clipped, so near-singular fields work."""
    val, vec = np.linalg.eigh(gamma)
    if val.min() < -1e-6 * max(val.max(), 1.0):
        raise ValueError("the coherence matrix is not positive semidefinite")
    return vec * np.sqrt(np.maximum(val, 0.0))


def add_noise(spectrum: np.ndarray, cfg: NoiseFieldConfig, density_db: Callable[[np.ndarray], np.ndarray], *, fs: float,
              n: int, positions_m: np.ndarray, c: float, excess_db: np.ndarray, rng: np.random.Generator,
              check: Check = never) -> None:
    """Add noise to one-sided DFTs (M, n//2 + 1) in place. ``density_db`` is in dB re 1 uPa^2/Hz, one-sided."""
    f = np.fft.rfftfreq(n, 1 / fs)
    band = np.flatnonzero((f >= max(cfg.band_hz[0], fs / n)) & (f <= cfg.band_hz[1]) & (f < fs / 2))
    scale = 10.0 ** (excess_db / 20.0)
    m = spectrum.shape[0]
    pieces = np.array_split(band, COHERENCE_BANDS if cfg.coherence == "isotropic" else 4)
    for idx in pieces:
        check()
        if idx.size == 0:
            continue
        w = rng.standard_normal((2, m, idx.size))
        # A one-sided density S gives E|X_k|^2 = S fs n / 2.
        x = (w[0] + 1j * w[1]) * np.sqrt(db_to_pow(density_db(f[idx])) * fs * n / 4)
        if cfg.coherence != "white":
            x = matrix_root(coherence_matrix(cfg, positions_m, float(f[idx].mean()), c)) @ x
        spectrum[:, idx[0]:idx[-1] + 1] += x * scale[:, None]
