"""Shared data structures of the echo kernels."""

from __future__ import annotations

import threading
from dataclasses import dataclass, field, fields
from typing import Callable, Protocol

import numpy as np

from ..config.models import ElementPatternConfig
from ..geometry.paths import leg_time
from ..progress import Check, never
from ..waveform import Pulse

ALL_VISIBLE = 0xFF
NUM_SUBARRAYS = 8
LN10_20 = np.log(10.0) / 20.0
# Held around every parallel Numba loop. Without OpenMP or TBB, which is the normal case on macOS, Numba aborts the
# process when two threads run parallel loops at once, for example a simulation during the first warm-up.
PARALLEL_LOOP = threading.Lock()


@dataclass(frozen=True)
class ScattererBatch:
    """One streamed block of scatterers; never the whole scene."""

    pos_w: np.ndarray                  # (K, 3) NED at transmit time, m
    vel_w: np.ndarray                  # (K, 3) m/s
    amp: np.ndarray                    # (K,) complex pressure ratio at 1 m; |amp|^2 = 10^(TS/10)
    source: str = "target"             # "target" or "seafloor"
    rx_visible: np.ndarray | None = None  # (K,) uint8, bit s set if sub-array s sees the scatterer

    def __len__(self) -> int:
        return self.pos_w.shape[0]


@dataclass(frozen=True)
class ElementSpectrum:
    """Part of the one-sided DFT of the real pressure at each element (numpy rfft scaling), uPa."""

    first_bin: int
    data: np.ndarray                   # (M, F) complex


@dataclass(frozen=True)
class PingPlan:
    """Everything a kernel needs that does not depend on the scatterers."""

    pulse: Pulse
    fs: float
    n_syn: int                         # samples in the synthesis window (record plus guard)
    c: float
    absorption: Callable[[np.ndarray], np.ndarray]   # dB/m for f in Hz
    source_peak: float                 # uPa at 1 m
    transmit_gain: Callable[[np.ndarray], np.ndarray]  # world unit vectors (K, 3) -> amplitude gain
    tx_w: np.ndarray                   # (3,) projector position at transmit time
    rx_w: np.ndarray                   # (M, 3) true element positions at transmit time
    vel_platform: np.ndarray           # (3,)
    look_w: np.ndarray                 # (3,) element normal
    axis_w: np.ndarray                 # (3,) array axis
    pattern: ElementPatternConfig
    doppler_model: str = "first_order"
    tolerance: float = 1e-4
    memory_cap_mb: int = 2048
    single_precision: bool = False
    device: str = "cuda"
    eta_bounds: tuple[float, float] = (1.0, 1.0)
    check: Check = never               # called inside long loops, raises to cancel
    alpha0: float = field(init=False, default=0.0)

    def __post_init__(self):
        object.__setattr__(self, "alpha0", float(self.absorption(np.array([self.pulse.f0]))[0]))

    @property
    def num_elements(self) -> int:
        return self.rx_w.shape[0]

    @property
    def duration(self) -> float:
        return self.n_syn / self.fs

    @property
    def wavelength(self) -> float:
        return self.c / self.pulse.f0

    @property
    def subarray(self) -> np.ndarray:
        """Sub-array index of every element, used by two-way shadowing."""
        m = self.num_elements
        order = np.argsort(self.rx_w @ self.axis_w, kind="stable")
        out = np.empty(m, np.int64)
        out[order] = np.arange(m) * NUM_SUBARRAYS // m
        return out


@dataclass(frozen=True)
class Outgoing:
    """Outgoing leg, solved once per scatterer."""

    pos_b: np.ndarray     # (K, 3) position at reflection
    vel: np.ndarray       # (K, 3)
    t_b: np.ndarray       # (K,)
    amp: np.ndarray       # (K,) complex uPa at 1 m behind the reflection, outgoing loss included
    eta_tx: np.ndarray    # (K,) outgoing part of the Doppler factor
    visible: np.ndarray   # (K,) uint8

    def part(self, at: slice) -> Outgoing:
        return Outgoing(*(getattr(self, f.name)[at] for f in fields(self)))


def outgoing_leg(plan: PingPlan, batch: ScattererBatch) -> Outgoing | None:
    """Solve the outgoing leg and drop scatterers that cannot contribute."""
    vis = np.full(len(batch), ALL_VISIBLE, np.uint8) if batch.rx_visible is None else batch.rx_visible
    keep = (vis != 0) & (batch.amp != 0)
    if not keep.any():
        return None
    x, v, a, vis = batch.pos_w[keep], batch.vel_w[keep], batch.amp[keep], vis[keep]
    d = x - plan.tx_w
    t_b = leg_time(d, v, plan.c)
    leg = d + v * t_b[:, None]
    r = plan.c * t_b
    u = leg / r[:, None]
    amp = a * plan.source_peak * plan.transmit_gain(u) / r * np.exp(-LN10_20 * plan.alpha0 * r)
    a_p, a_k = u @ plan.vel_platform, np.einsum("ki,ki->k", u, v)
    if plan.doppler_model == "exact":
        eta = (plan.c - a_k) / (plan.c - a_p)
    else:
        eta = 1.0 + (a_p - a_k) / plan.c
    # Arrivals must end inside the synthesis window; the engine sizes its guard so that only
    # echoes from beyond the recorded range are dropped here.
    latest = plan.duration - 2.0 * plan.pulse.duration
    inside = (2 * t_b < latest) & (amp != 0)
    if not inside.any():
        return None
    if not inside.all():
        leg, v, t_b, amp, eta, vis = (q[inside] for q in (leg, v, t_b, amp, eta, vis))
    return Outgoing(plan.tx_w + leg, v, t_b, amp, eta, vis)


class EchoKernel(Protocol):
    name: str

    def begin(self, plan: PingPlan) -> None: ...
    def add(self, batch: ScattererBatch) -> None: ...
    def finish(self) -> ElementSpectrum: ...
    def add_to(self, total: np.ndarray) -> None:
        """Like ``finish``, but adds the echoes to the full one-sided DFT (M, n_syn//2 + 1)."""
