"""Exact two-way propagation paths with a moving sonar and moving scatterers.

No plane-wave or stop-and-hop approximation is made. Each leg solves
``|d + v t| = c t`` for its travel time, where d is the separation at the start of the leg.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class Paths:
    tau: np.ndarray       # (M, K) arrival time of the pulse start, s
    r_tx: np.ndarray      # (K,) length of the outgoing leg, m
    r_rx: np.ndarray      # (M, K) length of the return leg, m
    eta: np.ndarray       # (M, K) Doppler time-scale factor
    u_tx: np.ndarray      # (K, 3) unit vector projector -> scatterer
    u_rx: np.ndarray      # (M, K, 3) unit vector receiver -> scatterer at reception
    t_bounce: np.ndarray  # (K,) time of reflection, s


def leg_time(d: np.ndarray, v: np.ndarray, c: float) -> np.ndarray:
    """Smallest positive t with |d + v t| = c t. d and v broadcast over a trailing axis of 3."""
    dv = np.einsum("...i,...i->...", d, v)
    dd = np.einsum("...i,...i->...", d, d)
    q = c * c - np.einsum("...i,...i->...", v, v)
    return (dv + np.sqrt(dv * dv + q * dd)) / q


def solve_paths(pos_w, vel_w, tx_w, rx_w, vel_platform, c: float, doppler_model: str = "first_order") -> Paths:
    """Paths from the projector to K scatterers and back to M receivers."""
    x = np.atleast_2d(np.asarray(pos_w, float))
    vk = np.broadcast_to(np.asarray(vel_w, float), x.shape)
    rx = np.atleast_2d(np.asarray(rx_w, float))
    vp = np.asarray(vel_platform, float)

    d1 = x - tx_w
    t_b = leg_time(d1, vk, c)
    leg1 = d1 + vk * t_b[:, None]
    xb = tx_w + leg1                                                   # scatterer at reflection
    d2 = (rx[:, None, :] + vp * t_b[None, :, None]) - xb[None]          # receiver minus scatterer
    t2 = leg_time(d2, vp, c)
    leg2 = -(d2 + vp * t2[..., None])                                   # receiver -> scatterer
    r1, r2 = c * t_b, c * t2
    u1 = leg1 / r1[:, None]
    u2 = leg2 / r2[..., None]
    a_p = u1 @ vp
    a_k = np.einsum("ki,ki->k", u1, vk)
    b_p = u2 @ vp
    b_k = np.einsum("mki,ki->mk", u2, vk)
    if doppler_model == "exact":
        eta = (c - a_k)[None] / (c - a_p)[None] * (c + b_p) / (c + b_k)
    else:
        eta = 1.0 + ((a_p - a_k)[None] + b_p - b_k) / c
    return Paths(t_b[None] + t2, r1, r2, eta, u1, u2, t_b)
