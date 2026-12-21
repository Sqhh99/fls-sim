"""Ambient noise spectral density in dB re 1 uPa^2/Hz.

Wind and thermal terms follow the usual Wenz-curve approximations (Coates, 1990).
Shipping and turbulence are negligible at the frequencies of a forward-looking sonar.
"""

from __future__ import annotations

import numpy as np

from .sonar_equation import db_to_pow, pow_to_db


def wind_noise(f_hz, wind_mps: float) -> np.ndarray:
    f = np.maximum(np.asarray(f_hz, dtype=float), 1.0) / 1e3
    return 50.0 + 7.5 * np.sqrt(wind_mps) + 20.0 * np.log10(f) - 40.0 * np.log10(f + 0.4)


def thermal_noise(f_hz) -> np.ndarray:
    f = np.maximum(np.asarray(f_hz, dtype=float), 1.0) / 1e3
    return -15.0 + 20.0 * np.log10(f)


def noise_density(f_hz, wind_mps: float, self_noise_db: float | None) -> np.ndarray:
    """Total one-sided noise density, power sum of wind, thermal and self-noise."""
    total = db_to_pow(wind_noise(f_hz, wind_mps)) + db_to_pow(thermal_noise(f_hz))
    if self_noise_db is not None:
        total = total + db_to_pow(self_noise_db)
    return pow_to_db(total)
