"""Discrete targets as scatterers."""

from __future__ import annotations

import numpy as np

from ..config.models import TargetConfig
from ..geometry.occlusion import Blocker
from ..geometry.paths import leg_time
from ..kernels.base import ScattererBatch


def position_at_reflection(t: TargetConfig, tx_w: np.ndarray, c: float) -> np.ndarray:
    """Target center when the pulse reaches it."""
    p, v = np.asarray(t.position_ned_m, float), np.asarray(t.velocity_ned_mps, float)
    return p + v * float(leg_time(p - tx_w, v, c))


def make_blockers(targets: list[TargetConfig], tx_w: np.ndarray, c: float) -> list[Blocker]:
    found = (Blocker.from_target(t, position_at_reflection(t, tx_w, c)) for t in targets)
    return [b for b in found if b is not None]


def target_scatterers(t: TargetConfig, blockers: list[Blocker], tx_w: np.ndarray, c: float,
                      rng: np.random.Generator) -> ScattererBatch:
    """Scatterers of one target. Their summed mean-square amplitude equals the target strength.

    Parts hidden behind other targets get zero amplitude. A target needs no such test against itself:
    the highlight model places points only where the projector sees the surface.
    """
    total = 10.0 ** (t.target_strength_db / 10.0)
    v = np.asarray(t.velocity_ned_mps, float)
    if t.echo_model == "point":
        pos = np.asarray(t.position_ned_m, float)[None]
        amp = np.array([np.sqrt(total)], complex)
    else:
        own = Blocker.from_target(t)
        pos, gain = own.lit_surface(tx_w, t.num_highlights, rng)
        amp = (rng.normal(size=gain.size) + 1j * rng.normal(size=gain.size)) * gain
        amp = amp * np.sqrt(total / np.sum(np.abs(amp) ** 2))
    at_reflection = pos + v * leg_time(pos - tx_w, np.broadcast_to(v, pos.shape), c)[:, None]
    for b in blockers:
        if b.target_id != t.id:
            amp = np.where(b.blocks(tx_w, at_reflection), 0.0, amp)
    return ScattererBatch(pos, np.broadcast_to(v, pos.shape).copy(), amp, "target")
