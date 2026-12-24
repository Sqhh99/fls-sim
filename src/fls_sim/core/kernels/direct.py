"""Direct kernel: samples the closed-form waveform s(eta (t - tau)) for every path.

This is the reference method. It makes no band-limiting or interpolation step, and is used for
discrete targets. Frequency-dependent absorption follows the instantaneous frequency, with a
first-order term for the slope of the pulse envelope.
"""

from __future__ import annotations

import numpy as np
import scipy.fft as sfft

from ..geometry.array import PATTERN_CODES, element_gain
from ..geometry.paths import leg_time
from .base import LN10_20, PARALLEL_LOOP, ElementSpectrum, Outgoing, PingPlan, ScattererBatch, outgoing_leg


def return_leg(plan: PingPlan, o: Outgoing, m) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Arrival time, Doppler factor and real gain for element(s) ``m`` (NumPy version of the Numba helper)."""
    c, vp = plan.c, plan.vel_platform
    d = plan.rx_w[m] + vp * o.t_b[:, None] - o.pos_b
    t2 = leg_time(d, vp, c)
    r = c * t2
    e = -(d + vp * t2[:, None]) / r[:, None]
    bp, bk = e @ vp, np.einsum("ki,ki->k", e, o.vel)
    eta = o.eta_tx * (c + bp) / (c + bk) if plan.doppler_model == "exact" else o.eta_tx + (bp - bk) / c
    g = element_gain(plan.pattern, e @ plan.look_w, e @ plan.axis_w, plan.wavelength)
    return o.t_b + t2, eta, g / r * np.exp(-LN10_20 * plan.alpha0 * r)


def absorption_slopes(plan: PingPlan) -> tuple[float, float]:
    """Linear and quadratic coefficients of alpha(f) - alpha(f0) over the pulse band."""
    half = max(plan.pulse.bandwidth / 2, 0.01 * plan.pulse.f0) * 1.05
    df = np.linspace(-half, half, 21)
    da = plan.absorption(plan.pulse.f0 + df) - plan.alpha0
    sol, *_ = np.linalg.lstsq(np.stack([df / half, (df / half) ** 2], axis=1), da, rcond=None)
    return float(sol[0] / half), float(sol[1] / half**2)


_BATCH = 2000        # scatterers between two checks for a cancel
_ROWS = 16           # elements per transform


class DirectKernel:
    def __init__(self, use_numba: bool):
        self.use_numba = use_numba
        self.name = "direct (numba)" if use_numba else "direct (numpy)"

    def begin(self, plan: PingPlan) -> None:
        self.plan = plan
        # Two more columns than samples, so that the spectrum fits into the same memory.
        self.out = np.zeros((plan.num_elements, plan.n_syn + 2))
        self.slopes = absorption_slopes(plan)

    def add(self, batch: ScattererBatch) -> None:
        o = outgoing_leg(self.plan, batch)
        if o is None:
            return
        for i in range(0, o.t_b.size, _BATCH):
            self.plan.check()
            (self._add_numba if self.use_numba else self._add_numpy)(o.part(slice(i, i + _BATCH)))

    def _add_numba(self, o: Outgoing) -> None:
        from .numba_ops import direct

        p, pu = self.plan, self.plan.pulse
        with PARALLEL_LOOP:
            direct(self.out, o.pos_b, o.vel, o.t_b, o.amp.real.copy(), o.amp.imag.copy(), o.eta_tx, o.visible, p.rx_w,
                   p.subarray, p.vel_platform, p.look_w, p.axis_w, p.c, p.doppler_model == "exact",
                   PATTERN_CODES[p.pattern.kind], p.pattern.exponent, p.pattern.width_m / p.wavelength, p.alpha0, p.fs,
                   pu.duration, pu.code, pu.f_start, pu.f_stop, pu.f0, pu.taper, *self.slopes)

    def _add_numpy(self, o: Outgoing) -> None:
        p, pu = self.plan, self.plan.pulse
        sub, (d1, d2) = p.subarray, self.slopes
        for m in range(p.num_elements):
            p.check()
            tau, eta, g = return_leg(p, o, m)
            g = g * ((o.visible >> sub[m]) & 1)
            for k in np.flatnonzero(g):
                n0 = max(0, int(np.ceil(tau[k] * p.fs)))
                n1 = min(p.n_syn, int(np.floor((tau[k] + pu.duration / eta[k]) * p.fs)) + 1)
                if n1 <= n0:
                    continue
                x = eta[k] * (np.arange(n0, n1) / p.fs - tau[k])
                df = pu.frequency(x) * eta[k] - pu.f0
                path = -LN10_20 * p.c * tau[k]
                h = np.exp(path * (d1 * df + d2 * df * df))
                edge = -1j * path * (d1 + 2 * d2 * df) * eta[k] * pu.envelope_slope(x) / (2 * np.pi)
                self.out[m, n0:n1] += (o.amp[k] * g[k] * h * (pu.envelope(x) + edge) * np.exp(1j * pu.phase(x))).real

    def finish(self) -> ElementSpectrum:
        out, self.out = self.out, None
        spec = out.view(complex)
        for i in range(0, out.shape[0], _ROWS):
            self.plan.check()
            spec[i:i + _ROWS] = sfft.rfft(out[i:i + _ROWS, :self.plan.n_syn], axis=1, workers=-1)
        return ElementSpectrum(0, spec)

    def add_to(self, total: np.ndarray) -> None:
        total += self.finish().data
