"""Random element errors and faulty channels."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from ..config.models import ImpairmentConfig


@dataclass(frozen=True)
class ElementErrors:
    response: np.ndarray        # (M,) complex gain, 0 for dead channels
    position_a: np.ndarray      # (M, 3) position error in the array frame, m
    noise_excess_db: np.ndarray  # (M,) extra noise
    dead: np.ndarray            # indices
    noisy: np.ndarray           # indices


def draw_errors(cfg: ImpairmentConfig, m: int, seed: int) -> ElementErrors:
    rng = np.random.default_rng([seed, 11])
    gain = 10.0 ** (cfg.gain_error_db_rms * rng.standard_normal(m) / 20.0)
    phase = np.radians(cfg.phase_error_deg_rms) * rng.standard_normal(m)
    pos = rng.standard_normal((m, 3)) * np.asarray(cfg.position_error_m_rms)
    order = rng.permutation(m)
    for label, idx in (("dead", cfg.dead_channels), ("noisy", cfg.noisy_channels)):
        bad = [i for i in idx if not 0 <= i < m]
        if bad:
            raise ValueError(f"impairments.{label}_channels: {bad} are outside 0..{m - 1}")
    dead = np.array(sorted(set(cfg.dead_channels) | set(order[:cfg.random_dead_count].tolist())), int)
    rest = [i for i in order.tolist() if i not in set(dead.tolist())]
    noisy = np.array(sorted(set(cfg.noisy_channels) | set(rest[:cfg.random_noisy_count])), int)
    response = gain * np.exp(1j * phase)
    response[dead] = 0.0
    excess = np.zeros(m)
    excess[noisy] = cfg.noisy_excess_db
    return ElementErrors(response, pos, excess, dead, noisy)
