"""Focused wideband delay-and-sum beamformer.

True two-way spherical delays are used at every range and bearing, so there is neither a
plane-wave error nor beam squint. Image points lie in the array plane; for a linear array any
other plane through its axis gives the same result.
"""

from __future__ import annotations

import math
from typing import Callable

import numpy as np

from ..kernels.backend import available_backends
from ..kernels.base import PARALLEL_LOOP
from ..progress import Check, never
from ..verify.theory import image_delays


def _numba_dsp():
    import numba as nb

    global _das
    try:
        return _das
    except NameError:
        pass

    @nb.njit(parallel=True, fastmath=True, cache=True, nogil=True)
    def _das(z, rate, t0, pos, tx, w, r, u, c, f_ref, half_pulse, out):
        M, N = z.shape
        two_pi = 2 * math.pi
        for b in nb.prange(u.size):
            co, si = math.sqrt(max(0.0, 1 - u[b] * u[b])), u[b]
            acc = np.zeros(r.size, np.complex128)
            for m in range(M):
                if w[m] == 0.0:
                    continue
                xm, ym, zm = pos[m, 0], pos[m, 1], pos[m, 2]
                for i in range(r.size):
                    px, py = r[i] * co, r[i] * si
                    d1 = math.sqrt((px - tx[0]) ** 2 + (py - tx[1]) ** 2 + tx[2] ** 2)
                    d2 = math.sqrt((px - xm) ** 2 + (py - ym) ** 2 + zm * zm)
                    tau = (d1 + d2) / c
                    x = (tau - t0) * rate
                    n = int(x) if x >= 0 else -1
                    if n < 0 or n >= N - 1:
                        continue
                    f = x - n
                    v = z[m, n] * (1 - f) + z[m, n + 1] * f
                    cyc = f_ref * (tau + half_pulse)
                    ph = two_pi * (cyc - math.floor(cyc))
                    acc[i] += w[m] * v * complex(math.cos(ph), math.sin(ph))
            out[:, b] = acc

    return _das


def beamform(z: np.ndarray, rate: float, t0: float, positions_a: np.ndarray, tx_a: np.ndarray, weights: np.ndarray,
             r: np.ndarray, u: np.ndarray, c: float, f_ref: float, half_pulse: float, *, backend: str | None = None,
             tick: Callable[[float], None] | None = None, check: Check = never) -> np.ndarray:
    """Image (len(r), len(u)) from compressed element samples ``z`` (M, N) at ``rate`` starting at ``t0``."""
    backend = backend or available_backends()[0]
    r, u = np.asarray(r, float), np.asarray(u, float)
    out = np.zeros((r.size, u.size), np.complex64)
    pos, tx = np.ascontiguousarray(positions_a, dtype=float), np.asarray(tx_a, float)
    chunk = 16
    if backend == "torch":
        return _beamform_torch(z, rate, t0, pos, tx, weights, r, u, c, f_ref, half_pulse, out, tick, check)
    for i in range(0, u.size, chunk):
        check()
        ub = u[i:i + chunk]
        if backend == "numba":
            part = np.empty((r.size, ub.size), np.complex64)
            with PARALLEL_LOOP:
                _numba_dsp()(z, rate, t0, pos, tx, weights, r, ub, c, f_ref, half_pulse, part)
            out[:, i:i + chunk] = part
        else:
            for j, uj in enumerate(ub):
                check()
                tau = image_delays(pos, tx, r, np.full(r.size, uj), c)
                x = (tau - t0) * rate
                n = np.floor(x).astype(np.int64)
                ok = (n >= 0) & (n < z.shape[1] - 1)
                n = np.where(ok, n, 0)
                f = x - n
                v = np.take_along_axis(z, n, 1) * (1 - f) + np.take_along_axis(z, n + 1, 1) * f
                cyc = f_ref * (tau + half_pulse)
                out[:, i + j] = np.sum(v * weights[:, None] * ok * np.exp(2j * np.pi * (cyc - np.floor(cyc))), 0)
        if tick:
            tick(min(1.0, (i + chunk) / u.size))
    return out


def _beamform_torch(z, rate, t0, pos, tx, weights, r, u, c, f_ref, half_pulse, out, tick, check):
    """Whole computation on the device, one beam at a time; delays and phases in float64."""
    import torch

    dev = torch.device("cuda" if torch.cuda.is_available() else "cpu")

    def d(a, dtype=torch.float64):
        return torch.as_tensor(np.ascontiguousarray(a), dtype=dtype, device=dev)

    zt, p, t, w, rr = d(z, torch.complex64), d(pos), d(tx), d(weights)[:, None], d(r)
    n_max = z.shape[1] - 1
    with torch.no_grad():
        for j, uj in enumerate(u):
            check()
            px, py = rr * math.sqrt(max(0.0, 1 - uj * uj)), rr * uj
            d1 = torch.sqrt((px - t[0]) ** 2 + (py - t[1]) ** 2 + t[2] ** 2)
            d2 = torch.sqrt((px - p[:, :1]) ** 2 + (py - p[:, 1:2]) ** 2 + p[:, 2:] ** 2)
            tau = (d1 + d2) / c
            x = (tau - t0) * rate
            n = torch.floor(x).long()
            ok = (n >= 0) & (n < n_max)
            n = torch.where(ok, n, torch.zeros_like(n))
            f = x - n
            v = torch.gather(zt, 1, n) * (1 - f) + torch.gather(zt, 1, n + 1) * f
            cyc = f_ref * (tau + half_pulse)
            out[:, j] = (v * torch.polar(w * ok, 2 * math.pi * (cyc - torch.floor(cyc)))).sum(0).cpu().numpy()
            if tick and j % 8 == 7:
                tick((j + 1) / u.size)
    return out
