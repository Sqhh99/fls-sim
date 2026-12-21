"""Sound speed and seawater absorption.

All absorption functions return dB/m for frequencies in Hz.
"""

from __future__ import annotations

import numpy as np

from ..config.models import EnvironmentConfig


def mackenzie_sound_speed(temperature_c: float, salinity_ppt: float, depth_m: float) -> float:
    """Sound speed in m/s, Mackenzie (1981) nine-term equation."""
    t, s, d = temperature_c, salinity_ppt, depth_m
    return (1448.96 + 4.591 * t - 5.304e-2 * t**2 + 2.374e-4 * t**3 + 1.340 * (s - 35) + 1.630e-2 * d
            + 1.675e-7 * d**2 - 1.025e-2 * t * (s - 35) - 7.139e-13 * t * d**3)


def francois_garrison(f_hz, temperature_c: float, salinity_ppt: float, ph: float, depth_m: float) -> np.ndarray:
    """Francois and Garrison (1982): boric acid, magnesium sulfate and pure water terms."""
    f = np.asarray(f_hz, dtype=float) / 1e3
    t, s, d = temperature_c, salinity_ppt, depth_m
    theta = 273.0 + t
    c = 1412.0 + 3.21 * t + 1.19 * s + 0.0167 * d

    a1 = 8.86 / c * 10 ** (0.78 * ph - 5)
    f1 = 2.8 * np.sqrt(s / 35.0) * 10 ** (4 - 1245 / theta)

    a2 = 21.44 * s / c * (1 + 0.025 * t)
    p2 = 1 - 1.37e-4 * d + 6.2e-9 * d**2
    f2 = 8.17 * 10 ** (8 - 1990 / theta) / (1 + 0.0018 * (s - 35))

    if t <= 20:
        a3 = 4.937e-4 - 2.59e-5 * t + 9.11e-7 * t**2 - 1.50e-8 * t**3
    else:
        a3 = 3.964e-4 - 1.146e-5 * t + 1.45e-7 * t**2 - 6.5e-10 * t**3
    p3 = 1 - 3.83e-5 * d + 4.9e-10 * d**2

    boric = a1 * f1 * f**2 / (f1**2 + f**2) if s > 0 else 0.0
    magnesium = a2 * p2 * f2 * f**2 / (f2**2 + f**2)
    return (boric + magnesium + a3 * p3 * f**2) / 1e3


def thorp(f_hz) -> np.ndarray:
    """Thorp's formula in its common metric form. Fitted for low frequencies (below about 50 kHz)."""
    f2 = (np.asarray(f_hz, dtype=float) / 1e3) ** 2
    db_per_kyd = 0.1 * f2 / (1 + f2) + 40 * f2 / (4100 + f2) + 2.75e-4 * f2 + 0.003
    return 1.0936 * db_per_kyd / 1e3


class Medium:
    """Sound speed and absorption for one environment."""

    def __init__(self, env: EnvironmentConfig, depth_m: float):
        self.env = env
        self.depth_m = float(depth_m)
        self.c = float(env.sound_speed_mps) if env.sound_speed_mps is not None else mackenzie_sound_speed(
            env.temperature_c, env.salinity_ppt, self.depth_m)

    def absorption(self, f_hz) -> np.ndarray:
        e = self.env
        if e.absorption_model == "none":
            return np.zeros_like(np.asarray(f_hz, dtype=float))
        if e.absorption_model == "thorp":
            return thorp(f_hz)
        return francois_garrison(f_hz, e.temperature_c, e.salinity_ppt, e.ph, self.depth_m)
