"""Predicted levels, output SNR and sidelobes, computed without the simulated signals."""

from __future__ import annotations

from functools import lru_cache

import numpy as np
from scipy.signal import windows

from ..config.models import ImagingConfig
from ..physics.sonar_equation import db_to_pow
from ..receiver.noise import coherence_matrix
from ..waveform import Pulse


def array_weights(cfg: ImagingConfig, positions_a: np.ndarray) -> np.ndarray:
    """Element weights of the imaging configuration that sum to 1."""
    return taper_weights(cfg.array_shading, cfg.taylor_sll_db, positions_a)


def taper_weights(kind: str, sll_db: float, positions_a: np.ndarray) -> np.ndarray:
    """Element weights that sum to 1. Tapers follow the element order along the array axis."""
    m = positions_a.shape[0]
    if kind == "none" or m < 3:
        w = np.ones(m)
    elif kind in ("hann", "hamming", "blackman"):
        w = getattr(windows, kind)(m + 2)[1:-1]        # without the zeros that Hann and Blackman have at their ends
    elif kind == "chebyshev":
        w = _chebyshev(m, sll_db)
    elif kind == "taylor":
        nbar = max(4, int(np.ceil(2 * (np.arccosh(10 ** (sll_db / 20)) / np.pi) ** 2 + 0.5)))
        w = windows.taylor(m, nbar=nbar, sll=sll_db, norm=False)
    else:
        raise ValueError(f"unknown window {kind!r}")
    out = np.empty(m)
    out[np.argsort(positions_a[:, 1], kind="stable")] = w
    return out / out.sum()


def _chebyshev(m: int, sll_db: float) -> np.ndarray:
    """Dolph-Chebyshev weights: every sidelobe lies ``sll_db`` below the main lobe."""
    x = np.cosh(np.arccosh(10 ** (sll_db / 20)) / (m - 1)) * np.cos(np.pi * np.arange(m) / m)
    # Chebyshev polynomial of order m - 1, sampled at the frequencies of the DFT.
    p = np.where(np.abs(x) <= 1, np.cos((m - 1) * np.arccos(np.clip(x, -1, 1))),
                 np.sign(x) ** (m - 1) * np.cosh((m - 1) * np.arccosh(np.maximum(np.abs(x), 1))))
    n = np.arange(m) - (m - 1) / 2
    w = np.cos(2 * np.pi * np.outer(n, np.arange(m)) / m) @ p
    return w / w.max()


def image_delays(positions_a: np.ndarray, tx_a: np.ndarray, r: np.ndarray, u: np.ndarray, c: float) -> np.ndarray:
    """Two-way delay (M, P) for image points at range r and sine of bearing u in the array plane."""
    p = np.stack([r * np.sqrt(np.maximum(1 - u * u, 0)), r * u, np.zeros_like(r)], axis=-1)
    return (np.linalg.norm(p - tx_a, axis=-1)[None]
            + np.linalg.norm(p[None] - positions_a[:, None, :], axis=-1)) / c


def output_snr_db(setup, amplitude: np.ndarray, r: float, sin_bearing: float, doppler_loss_db: float = 0.0) -> float:
    """SNR of the image peak: received energy over noise density, plus array gain.

    ``amplitude`` holds the peak pressure at each nominal element in uPa. The array term uses the
    element noise covariance after focusing on the target, so it is exact for correlated noise.
    A spectral window in the matched filter costs the usual mismatch loss, which is included.
    """
    cfg, pulse, c = setup.cfg, setup.plan.pulse, setup.medium.c
    if not cfg.noise_field.enabled:
        return float("inf")
    w = array_weights(cfg.imaging, setup.array.positions_a)
    tau = image_delays(setup.array.positions_a, setup.tx_a, np.array([r]), np.array([sin_bearing]), c)[:, 0]
    half = pulse.bandwidth / 2 + 4.0 / pulse.duration
    f = np.linspace(pulse.f0 - half, pulse.f0 + half, 161)
    p = np.abs(pulse.spectrum(f)) ** 2
    p *= pulse.energy / (p.sum() * (f[1] - f[0]))        # exact pulse energy
    win = spectral_window(cfg.imaging, pulse, f)
    df = f[1] - f[0]
    every = 4                                             # the array term varies slowly with frequency
    array_noise = []
    for fi in f[::every]:
        v = w * np.exp(2j * np.pi * fi * tau)
        gamma = coherence_matrix(cfg.noise_field, setup.array.positions_a, float(fi), c)
        array_noise.append(np.real(v @ gamma @ v.conj()))
    density = db_to_pow(setup.noise_density(f)) * np.interp(f, f[::every], array_noise)
    noise = np.sum(p * win**2 * density) * df
    signal = np.abs(np.sum(w * amplitude)) ** 2 / 2 * (np.sum(p * win) * df) ** 2
    return float(10 * np.log10(signal / noise) + doppler_loss_db)


def peak_to_sidelobe_db(cut: np.ndarray) -> float:
    """Highest sidelobe relative to the main peak of a one-dimensional cut, dB (negative)."""
    a = np.abs(cut)
    k = int(np.argmax(a))
    left, right = k, k
    while left > 0 and a[left - 1] <= a[left]:
        left -= 1
    while right < a.size - 1 and a[right + 1] <= a[right]:
        right += 1
    side = max(a[:left].max(initial=0.0), a[right + 1:].max(initial=0.0))
    return float(20 * np.log10(side / a[k])) if side > 0 else float("-inf")


def spectral_window(cfg: ImagingConfig, pulse: Pulse, f: np.ndarray) -> np.ndarray:
    return _window(cfg.range_window, pulse, f)


def _window(kind: str, pulse: Pulse, f: np.ndarray) -> np.ndarray:
    if kind == "none" or pulse.kind == "cw":
        return np.ones_like(f)
    x = (f - pulse.f0) / pulse.bandwidth
    return np.where(np.abs(x) <= 0.5, np.cos(np.pi * np.clip(x, -0.5, 0.5)) ** 2, 0.0)


def range_pslr_db(cfg: ImagingConfig, pulse: Pulse, c: float, span_m: float, eta: float = 1.0) -> float:
    """Range PSLR within +-span_m of the peak, from the pulse ambiguity function at Doppler factor eta."""
    return _range_pslr(cfg.range_window, pulse, c, span_m, eta)


@lru_cache(maxsize=256)
def _range_pslr(window: str, pulse: Pulse, c: float, span_m: float, eta: float) -> float:
    half = pulse.bandwidth / 2 + 200.0 / pulse.duration
    f = np.linspace(pulse.f0 - half, pulse.f0 + half, 8001)
    p = pulse.spectrum(f, eta) * np.conj(pulse.spectrum(f)) * _window(window, pulse, f)

    def cut(r: np.ndarray) -> np.ndarray:
        out = np.empty(r.size)
        for i in range(0, r.size, 400):
            out[i:i + 400] = np.abs(np.exp(4j * np.pi / c * np.outer(r[i:i + 400], f - pulse.f0)) @ p)
        return out

    shift = abs(eta - 1) * pulse.f0 * pulse.duration / pulse.effective_bandwidth * c / 2
    coarse = np.linspace(-1.5 * shift - 1e-6, 1.5 * shift + 1e-6, 401)
    peak = coarse[int(np.argmax(cut(coarse)))]
    return peak_to_sidelobe_db(cut(peak + np.linspace(-span_m, span_m, 2401)))


def bearing_pslr_db(setup, r: float, sin_bearing: float, u: np.ndarray) -> float:
    """Bearing PSLR at the target range from a noise-free wideband array model."""
    pos, c, pulse = setup.array.positions_a, setup.medium.c, setup.plan.pulse
    w = array_weights(setup.cfg.imaging, pos)
    half = pulse.bandwidth / 2 + 4.0 / pulse.duration
    f = np.linspace(pulse.f0 - half, pulse.f0 + half, 81)
    p = np.abs(pulse.spectrum(f)) ** 2 * spectral_window(setup.cfg.imaging, pulse, f)
    tau0 = image_delays(pos, setup.tx_a, np.array([r]), np.array([sin_bearing]), c)
    tau = image_delays(pos, setup.tx_a, np.full(u.shape, r), u, c)
    diff = tau - tau0
    out = np.zeros(u.size, complex)
    ramp = w[:, None] * np.exp(2j * np.pi * f[0] * diff)
    step = np.exp(2j * np.pi * (f[1] - f[0]) * diff)
    for pi in p:                     # advance the phase from one frequency to the next
        out += pi * ramp.sum(axis=0)
        ramp *= step
    return peak_to_sidelobe_db(out)
