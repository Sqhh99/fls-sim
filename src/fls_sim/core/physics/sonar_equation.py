"""Active sonar equation in standard levels (dB re 1 uPa)."""

from __future__ import annotations

import numpy as np

SQRT2 = np.sqrt(2.0)


def db_to_amp(db):
    return 10.0 ** (np.asarray(db, dtype=float) / 20.0)


def db_to_pow(db):
    return 10.0 ** (np.asarray(db, dtype=float) / 10.0)


def pow_to_db(p, floor: float = 1e-300):
    return 10.0 * np.log10(np.maximum(p, floor))


def amp_to_db(a, floor: float = 1e-150):
    return 20.0 * np.log10(np.maximum(np.abs(a), floor))


def source_peak_upa(source_level_db: float) -> float:
    """Peak pressure in uPa at 1 m of a pulse whose RMS level is ``source_level_db``."""
    return float(SQRT2 * db_to_amp(source_level_db))


def transmission_loss(r_m, alpha_db_per_m) -> np.ndarray:
    """One-way loss in dB: spherical spreading plus absorption."""
    r = np.asarray(r_m, dtype=float)
    return 20.0 * np.log10(r) + np.asarray(alpha_db_per_m) * r


def echo_level(sl_db: float, r_tx_m, r_rx_m, alpha_db_per_m, ts_db) -> np.ndarray:
    """RMS echo level at a receiver, dB re 1 uPa."""
    return sl_db - transmission_loss(r_tx_m, alpha_db_per_m) - transmission_loss(r_rx_m, alpha_db_per_m) + ts_db


def lambert_backscatter(lambert_db: float, sin_grazing) -> np.ndarray:
    """Backscattering strength per square metre, dB."""
    return lambert_db + 20.0 * np.log10(np.maximum(np.asarray(sin_grazing, dtype=float), 1e-9))
