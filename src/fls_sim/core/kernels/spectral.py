"""Spectral kernel: exact pulse spectra on a coarse baseband grid, for millions of scatterers.

1. Every arrival (mid-pulse time, complex amplitude at the reference frequency) is spread over
   ``w`` samples of a baseband grid with a compact "exponential of semicircle" window.
2. One FFT per element turns the grid into the sum of phase ramps exp(-j 2 pi f tau) at every
   frequency at once. Dividing by the window's transform removes the spreading. This is a
   type-1 non-uniform FFT, so true time delays are kept across the whole band.
3. The result is multiplied by the exact pulse spectrum. Doppler scaling is interpolated
   between spectra computed at a few Chebyshev values of eta.
4. Frequency-dependent absorption depends on arrival time only, because path length = c tau.
   It is applied as a short power series in (alpha(f) - alpha(f0)) c tau.
"""

from __future__ import annotations

import math
from collections.abc import Iterator

import numpy as np
import scipy.fft as sfft

from ..geometry.array import PATTERN_CODES
from .base import LN10_20, PARALLEL_LOOP, ElementSpectrum, Outgoing, PingPlan, ScattererBatch, outgoing_leg
from .direct import return_leg

OVERSAMPLING = 2.0


def window_width(tolerance: float) -> int:
    """Spreading width that keeps the aliasing error well below the tolerance at 2x oversampling."""
    return 4 if tolerance >= 3e-3 else 6 if tolerance >= 3e-5 else 8


def chebyshev_nodes(lo: float, hi: float, count: int) -> tuple[np.ndarray, np.ndarray]:
    """Chebyshev nodes on [lo, hi] and their barycentric weights."""
    th = (2 * np.arange(count) + 1) * np.pi / (2 * count)
    return 0.5 * (lo + hi) + 0.5 * (hi - lo) * np.cos(th), (-1.0) ** np.arange(count) * np.sin(th)


def doppler_node_count(eta_span: float, f_max: float, duration: float, tolerance: float) -> int:
    """Smallest node count whose interpolation error over the pulse stays below the tolerance."""
    half_phase = 2 * np.pi * f_max * (duration / 2) * (eta_span / 2)
    if half_phase < tolerance:
        return 1
    for q in range(2, 200):
        if math.log(2) + q * math.log(half_phase / 2) - math.lgamma(q + 1) < math.log(tolerance):
            return q
    raise ValueError("the Doppler spread over one pulse is too large for the spectral kernel")


class _Grid:
    """Frequency and time grids derived from a plan."""

    def __init__(self, plan: PingPlan):
        pu = plan.pulse
        dur = plan.duration
        spread = max(abs(plan.eta_bounds[0] - 1), abs(plan.eta_bounds[1] - 1))
        half = pu.half_band(plan.fs) + pu.f0 * spread
        self.k_ref = int(round(pu.f0 * dur))
        self.f_ref = self.k_ref / dur
        self.half_bins = min(int(math.ceil(half * dur)), self.k_ref - 1, plan.n_syn // 2 - self.k_ref)
        self.ng = sfft.next_fast_len(int(math.ceil(OVERSAMPLING * (2 * self.half_bins + 1))))
        self.fg = self.ng / dur
        self.bins = np.arange(-self.half_bins, self.half_bins + 1)
        self.freq = self.f_ref + self.bins / dur
        self.w = window_width(plan.tolerance)
        self.beta = 2.30 * self.w
        x, wq = np.polynomial.legendre.leggauss(64 + 8 * self.w)
        ker = np.exp(self.beta * (np.sqrt(1 - x * x) - 1)) * wq * self.w / 2
        self.window_ft = np.cos(np.pi * self.w * np.outer(self.bins / self.ng, x)) @ ker

        lo, hi = plan.eta_bounds
        q = doppler_node_count(hi - lo, float(self.freq[-1]), pu.duration, plan.tolerance)
        if q == 1:
            self.nodes, self.bary = np.array([0.5 * (lo + hi)]), np.array([1.0])
        else:
            self.nodes, self.bary = chebyshev_nodes(lo, hi, q)
        self.pulse_spectra = np.stack([pu.spectrum(self.freq, e) for e in self.nodes])

        # Absorption series: exp(u(f) v(t)) = sum u^p v^p / p!
        self.u = -LN10_20 * (plan.absorption(self.freq) - plan.alpha0)
        self.v = plan.c * np.maximum(np.arange(self.ng) / self.fg - pu.duration / 2, 0.0)
        inband = np.abs(self.freq - pu.f0) <= max(pu.bandwidth / 2, 2 / pu.duration) * 1.05
        size = float(np.abs(self.u[inband]).max() * self.v[-1])
        self.terms = 1
        while size > 0 and self.terms < 40 and self.terms * math.log(size) - math.lgamma(self.terms + 1) > math.log(
                plan.tolerance * 0.3):
            self.terms += 1


class SpectralKernel:
    """NumPy and Numba versions. The PyTorch version overrides the batch step."""

    def __init__(self, backend: str):
        self.backend = backend
        self.name = f"spectral ({backend})"

    def begin(self, plan: PingPlan) -> None:
        self.plan = plan
        self.grid = _Grid(plan)
        g = self.grid
        dtype = np.complex64 if plan.single_precision else np.complex128
        self.acc = np.zeros((plan.num_elements, g.ng, g.nodes.size), dtype)
        self.paths_done = 0

    @property
    def batch_size(self) -> int:
        """Scatterers per batch that respect the memory cap, after the element spectra took their share."""
        cap = max(0.0, self.plan.memory_cap_mb * 1e6 - self.acc.nbytes)
        if self.backend == "numba":
            return int(min(200_000, max(1000, cap // 400)))
        # Small enough for sub-second cancel; the second term is the cost of one element row.
        return int(min(15_000, max(1000, cap // (64 * self.grid.w + 200))))

    def add(self, batch: ScattererBatch) -> None:
        o = outgoing_leg(self.plan, batch)
        if o is None:
            return
        n = o.t_b.size
        step = self.batch_size
        for i in range(0, n, step):
            self.plan.check()
            self._deposit(o.part(slice(i, i + step)))
        self.paths_done += n * self.plan.num_elements

    def _deposit(self, o: Outgoing) -> None:
        if self.backend == "numba":
            self._deposit_numba(o)
        else:
            self._deposit_numpy(o)

    def _deposit_numba(self, o: Outgoing) -> None:
        from .numba_ops import spread

        p, g = self.plan, self.grid
        with PARALLEL_LOOP:
            spread(self.acc, o.pos_b, o.vel, o.t_b, o.amp.real.copy(), o.amp.imag.copy(), o.eta_tx, o.visible, p.rx_w,
                   p.subarray, p.vel_platform, p.look_w, p.axis_w, p.c, p.doppler_model == "exact",
                   PATTERN_CODES[p.pattern.kind], p.pattern.exponent, p.pattern.width_m / p.wavelength, p.alpha0,
                   g.f_ref, p.pulse.duration, g.fg, g.nodes, g.bary, g.w, g.beta)

    def _deposit_numpy(self, o: Outgoing) -> None:
        p, g = self.plan, self.grid
        sub, offs = p.subarray, np.arange(g.w)
        for m in range(p.num_elements):
            p.check()
            tau, eta, gain = return_leg(p, o, m)
            tc = tau + 0.5 * p.pulse.duration / eta
            gain = gain * ((o.visible >> sub[m]) & 1) * (tc < p.duration)
            cyc = g.f_ref * tc
            val = o.amp * gain * np.exp(-2j * np.pi * (cyc - np.floor(cyc)))
            x = tc * g.fg
            i0 = np.ceil(x - 0.5 * g.w).astype(np.int64)
            idx = i0[:, None] + offs
            z = (idx - x[:, None]) * (2.0 / g.w)
            ker = np.exp(g.beta * (np.sqrt(np.maximum(1 - z * z, 0)) - 1))
            idx = (idx % g.ng).ravel()
            lag = self._node_weights(eta)
            for q in range(g.nodes.size):
                c = ((val * lag[:, q])[:, None] * ker).ravel()
                self.acc[m, :, q] += (np.bincount(idx, c.real, g.ng) + 1j * np.bincount(idx, c.imag, g.ng))

    def _node_weights(self, eta: np.ndarray) -> np.ndarray:
        g = self.grid
        if g.nodes.size == 1:
            return np.ones((eta.size, 1))
        d = eta[:, None] - g.nodes
        d[np.abs(d) < 1e-15] = 1e-15
        lag = g.bary / d
        return lag / lag.sum(axis=1, keepdims=True)

    def finish(self) -> ElementSpectrum:
        out = np.empty((self.plan.num_elements, self.grid.bins.size), complex)
        for m, row in self._spectra():
            out[m] = row
        return ElementSpectrum(self.grid.k_ref - self.grid.half_bins, out)

    def add_to(self, total: np.ndarray) -> None:
        g = self.grid
        for m, row in self._spectra():
            total[m, g.k_ref - g.half_bins:g.k_ref + g.half_bins + 1] += row

    def _spectra(self) -> Iterator[tuple[int, np.ndarray]]:
        """The finished spectrum of one element after the other. Ends the accumulation."""
        p, g = self.plan, self.grid
        acc, self.acc = self._collect(), None
        pick = g.bins % g.ng
        scale = p.fs / 2 / g.window_ft
        for m in range(p.num_elements):
            p.check()
            row = acc[m].T.astype(complex)                       # (Q, Ng)
            total = np.zeros(g.bins.size, complex)
            for t in range(g.terms):
                if t:
                    row *= g.v / t
                spec = sfft.fft(row, axis=1)[:, pick]
                total += g.u**t * np.einsum("qf,qf->f", spec, g.pulse_spectra)
            yield m, total * scale

    def _collect(self) -> np.ndarray:
        return self.acc


class TorchSpectralKernel(SpectralKernel):
    """Same algorithm in PyTorch. Delays and phases use float64, so the device must support it."""

    def __init__(self, device: str):
        super().__init__("torch")
        import torch

        self.torch = torch
        self.device = torch.device(device)
        self.name = f"spectral (torch, {self.device})"

    def begin(self, plan: PingPlan) -> None:
        torch = self.torch
        self.plan, self.grid = plan, _Grid(plan)
        g, m = self.grid, plan.num_elements
        self.ctype = torch.complex64 if plan.single_precision else torch.complex128
        self.rtype = torch.float32 if plan.single_precision else torch.float64
        try:
            self.acc = torch.zeros((m * g.ng, g.nodes.size), dtype=self.ctype, device=self.device)
        except torch.cuda.OutOfMemoryError:
            raise MemoryError("the GPU has too little free memory for the element spectra") from None

        def dev(a, dtype=torch.float64):
            return torch.as_tensor(np.ascontiguousarray(a), dtype=dtype, device=self.device)

        self._rx, self._vp = dev(plan.rx_w), dev(plan.vel_platform)
        self._look, self._axis = dev(plan.look_w), dev(plan.axis_w)
        self._nodes, self._bary = dev(g.nodes), dev(g.bary)
        self._sub = dev(plan.subarray, torch.int64)
        self._row = (torch.arange(m, device=self.device) * g.ng)[:, None]
        self.paths_done = 0
        self._batch = max(64, int(plan.memory_cap_mb * 1e6 / (m * (420 + 40 * g.nodes.size))))
        self._size_batch()

    @property
    def batch_size(self) -> int:
        return self._batch

    def _size_batch(self) -> None:
        """Halve the batch until a zero-amplitude trial fits. Adding zeros leaves the sum unchanged."""
        if self.device.type != "cuda":
            self._batch = min(self._batch, 50_000)
            return
        while True:
            n = self._batch
            far = self.plan.tx_w + np.tile(self.plan.look_w * 0.25 * self.plan.c * self.plan.duration, (n, 1))
            trial = Outgoing(far, np.zeros((n, 3)), np.full(n, 0.25 * self.plan.duration), np.zeros(n, complex),
                             np.ones(n), np.full(n, 0xFF, np.uint8))
            try:
                self._deposit(trial)
                return
            except self.torch.cuda.OutOfMemoryError:
                self.torch.cuda.empty_cache()
                if n <= 64:
                    raise MemoryError("the GPU has too little free memory for one 64-scatterer batch") from None
                self._batch = n // 2

    def _deposit(self, o: Outgoing) -> None:
        torch, p, g = self.torch, self.plan, self.grid

        def dev(a, dtype=torch.float64):
            return torch.as_tensor(np.ascontiguousarray(a), dtype=dtype, device=self.device)

        with torch.no_grad():
            pb, tb, etat = dev(o.pos_b), dev(o.t_b), dev(o.eta_tx)
            vel, amp = dev(o.vel), dev(o.amp, torch.complex128)
            vp, c = self._vp, p.c
            d = self._rx[:, None, :] + vp * tb[None, :, None] - pb[None]
            dv, dd = d @ vp, (d * d).sum(-1)
            q = c * c - float(p.vel_platform @ p.vel_platform)
            t2 = (dv + torch.sqrt(dv * dv + q * dd)) / q
            r = c * t2
            e = -(d + vp * t2[..., None]) / r[..., None]
            del d, dv, dd
            bp, bk = e @ vp, (e * vel[None]).sum(-1)
            eta = etat * (c + bp) / (c + bk) if p.doppler_model == "exact" else etat + (bp - bk) / c
            gain = torch.exp(-LN10_20 * p.alpha0 * r) / r
            if p.pattern.kind != "omni":
                cl = e @ self._look
                if p.pattern.kind == "cosine":
                    gain = gain * cl.clamp_min(0.0) ** p.pattern.exponent
                else:
                    gain = gain * torch.sinc(p.pattern.width_m / p.wavelength * (e @ self._axis)) * (cl > 0)
            del e, bp, bk, r
            if not np.all(o.visible == 0xFF):
                gain = gain * ((dev(o.visible, torch.int64)[None] >> self._sub[:, None]) & 1)
            tc = tb + t2 + 0.5 * p.pulse.duration / eta
            gain = gain * (tc < p.duration)
            cyc = g.f_ref * tc
            val = amp * torch.polar(gain, -2 * math.pi * (cyc - torch.floor(cyc)))
            del cyc, gain, t2
            if g.nodes.size == 1:
                src = val[..., None]
            else:
                diff = eta[..., None] - self._nodes
                diff = torch.where(diff.abs() < 1e-15, torch.full_like(diff, 1e-15), diff)
                lag = self._bary / diff
                src = val[..., None] * (lag / lag.sum(-1, keepdim=True))
                del diff, lag
            src = src.reshape(-1, g.nodes.size).to(self.ctype)
            x = tc * g.fg
            i0 = torch.ceil(x - 0.5 * g.w)
            for j in range(g.w):
                z = (i0 + j - x) * (2.0 / g.w)
                ker = torch.exp(g.beta * (torch.sqrt((1 - z * z).clamp_min(0)) - 1)).to(self.rtype)
                idx = ((i0 + j).long() % g.ng + self._row).reshape(-1)
                self.acc.index_add_(0, idx, src * ker.reshape(-1, 1))

    def _collect(self) -> np.ndarray:
        return self.acc.reshape(self.plan.num_elements, self.grid.ng, -1).cpu().numpy()
