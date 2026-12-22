"""Focused element samples: the input of every algorithm that looks at single elements."""

from __future__ import annotations

import math

import numpy as np

from ..kernels.backend import _has
from ..verify.theory import image_delays


def _numba_focus():
    import numba as nb

    global _focus
    try:
        return _focus
    except NameError:
        pass

    # Serial on purpose: the caller runs one beam per thread.
    @nb.njit(fastmath=True, cache=True, nogil=True)
    def _focus(z, order, rate, t0, pos, tx, r, u, c, f_ref, half_pulse, out):
        co, last = math.sqrt(max(0.0, 1 - u * u)), z.shape[1] - 1
        for k in range(order.size):
            m = order[k]
            xm, ym, zm = pos[m, 0], pos[m, 1], pos[m, 2]
            for i in range(r.size):
                px, py = r[i] * co, r[i] * u
                d1 = math.sqrt((px - tx[0]) ** 2 + (py - tx[1]) ** 2 + tx[2] ** 2)
                d2 = math.sqrt((px - xm) ** 2 + (py - ym) ** 2 + zm * zm)
                tau = (d1 + d2) / c
                x = (tau - t0) * rate
                n = int(x) if x >= 0 else -1
                if n < 0 or n >= last:
                    out[i, k] = 0
                    continue
                f = x - n
                cyc = f_ref * (tau + half_pulse)
                ph = 2 * math.pi * (cyc - math.floor(cyc))
                out[i, k] = (z[m, n] * (1 - f) + z[m, n + 1] * f) * complex(math.cos(ph), math.sin(ph))

    return _focus


class Focuser:
    """Samples of all elements after the exact two-way delays to points along one beam."""

    def __init__(self, z: np.ndarray, rate: float, positions_a: np.ndarray, tx_a: np.ndarray, c: float, f_ref: float,
                 half_pulse: float, *, numba: bool = True):
        self.z, self.rate, self.c, self.f_ref, self.half_pulse = z, rate, c, f_ref, half_pulse
        self.pos, self.tx = np.ascontiguousarray(positions_a, dtype=float), np.asarray(tx_a, float)
        self.order = np.argsort(self.pos[:, 1], kind="stable")
        self._fast = _numba_focus() if numba and _has("numba") else None

    def channels(self, r: np.ndarray, u: float) -> np.ndarray:
        """(ranges, elements) complex64, elements in order along the array."""
        r = np.asarray(r, float)
        if self._fast is not None:
            out = np.empty((r.size, self.order.size), np.complex64)
            self._fast(self.z, self.order, self.rate, 0.0, self.pos, self.tx, r, float(u), self.c, self.f_ref,
                       self.half_pulse, out)
            return out
        tau = image_delays(self.pos[self.order], self.tx, r, np.full(r.size, float(u)), self.c)
        x = tau * self.rate
        n = np.floor(x).astype(np.int64)
        ok = (n >= 0) & (n < self.z.shape[1] - 1)
        n = np.where(ok, n, 0)
        f = x - n
        rows = self.order[:, None]
        v = self.z[rows, n] * (1 - f) + self.z[rows, n + 1] * f
        return (v * ok * np.exp(2j * np.pi * ((self.f_ref * (tau + self.half_pulse)) % 1.0))).T.astype(np.complex64)
