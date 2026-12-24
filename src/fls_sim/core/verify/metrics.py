"""Measured target position, sidelobes and SNR from compressed element data."""

from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np

from ..processing.beamformer import beamform
from ..processing.matched_filter import Compressed
from ..progress import Check, never
from ..results import TargetTruth
from .theory import array_weights, bearing_pslr_db, image_delays, peak_to_sidelobe_db, range_pslr_db


@dataclass(frozen=True)
class TargetMeasurement:
    id: str
    range_m: float
    bearing_deg: float
    peak_db: float                    # RMS, dB re 1 uPa at one element
    range_error_m: float              # after removing the known Doppler shift
    range_error_raw_m: float          # before removing it
    bearing_error_deg: float
    level_error_db: float
    range_pslr_db: float
    range_pslr_theory_db: float
    bearing_pslr_db: float
    bearing_pslr_theory_db: float

    def as_dict(self) -> dict:
        return asdict(self)


class LocalImager:
    """Evaluates image points near one position from finely sampled matched-filter output."""

    def __init__(self, setup, comp: Compressed, r: float, span_m: float, sines=(-1.0, 1.0)):
        self.setup, self.comp = setup, comp
        pos, c = setup.array.positions_a, setup.medium.c
        u = np.linspace(max(-1.0, sines[0]), min(1.0, sines[1]), 33)
        tau = np.concatenate([image_delays(pos, setup.tx_a, np.full(33, max(q, 0.0)), u, c).ravel()
                              for q in (r - span_m, r + span_m)])
        self.rate = 48.0 * max(setup.plan.pulse.effective_bandwidth, 2e3)
        self.t0 = float(tau.min()) - 4 / self.rate
        count = int((tau.max() - self.t0) * self.rate) + 8
        self.z = comp.window(self.t0, self.rate, count)
        self.w = array_weights(setup.cfg.imaging, pos)

    def image(self, r, u) -> np.ndarray:
        s = self.setup
        return beamform(self.z, self.rate, self.t0, s.array.positions_a, s.tx_a, self.w, np.atleast_1d(r),
                        np.atleast_1d(u), s.medium.c, self.comp.f_ref, self.comp.half_pulse,
                        backend="numba" if s.backend != "numpy" and _numba() else "numpy")


def _numba() -> bool:
    from ..kernels.backend import available_backends

    return "numba" in available_backends()


def _vertex(y0: float, y1: float, y2: float) -> float:
    """Offset of a parabola's vertex from the middle of three equally spaced samples, in steps."""
    den = y0 - 2 * y1 + y2
    return 0.0 if den == 0 else float(np.clip(0.5 * (y0 - y2) / den, -1, 1))


def find_peak(im: LocalImager, r0: float, u0: float, dr: float, du: float) -> tuple[float, float, complex]:
    """Peak position by repeated grid search and a final parabola fit.

    The first grid is shifted off ``r0, u0`` on purpose, so the expected position is never a grid
    point and cannot be returned by construction.
    """
    n = 13
    r0, u0 = r0 + 0.137 * dr, u0 - 0.113 * du
    for _ in range(4):
        r = np.linspace(max(r0 - dr, 1e-3), r0 + dr, n)
        u = np.linspace(max(u0 - du, -1.0), min(u0 + du, 1.0), n)
        a = np.abs(im.image(r, u))
        i, j = np.unravel_index(int(np.argmax(a)), a.shape)
        r0, u0 = float(r[i]), float(u[j])
        if 0 < i < n - 1:
            r0 += _vertex(a[i - 1, j], a[i, j], a[i + 1, j]) * (r[1] - r[0])
        if 0 < j < n - 1:
            u0 += _vertex(a[i, j - 1], a[i, j], a[i, j + 1]) * (u[1] - u[0])
        dr, du = dr * 0.35, du * 0.35
    return r0, u0, complex(im.image(r0, u0)[0, 0])


def measure_target(setup, comp: Compressed, truth: TargetTruth, *, sidelobes: bool = True,
                   check: Check = never) -> TargetMeasurement:
    """Compare the image of one target with its ground truth. ``check`` may raise to cancel."""
    dr, du = setup.range_cell_m, setup.sine_cell
    r_exp = truth.image_range_m + truth.doppler_range_shift_m
    u_exp = np.sin(np.radians(truth.image_cone_deg))
    span = 12 * dr
    near = LocalImager(setup, comp, r_exp, span, (u_exp - 3 * du, u_exp + 3 * du))
    r, u, val = find_peak(near, r_exp, u_exp, 1.5 * dr, 1.5 * du)
    peak = 20 * np.log10(abs(val)) - 10 * np.log10(2)
    bearing = float(np.degrees(np.arcsin(u)))
    out = dict(rp=np.nan, rt=np.nan, bp=np.nan, bt=np.nan)
    check()
    if sidelobes:
        rr = np.linspace(max(r - span * 0.95, 1e-3), r + span * 0.95, 1601)
        out["rp"] = peak_to_sidelobe_db(near.image(rr, u)[:, 0])
        out["rt"] = range_pslr_db(setup.cfg.imaging, setup.plan.pulse, setup.medium.c, span * 0.95, truth.doppler_factor)
        check()
        half = np.sin(np.radians(setup.cfg.imaging.sector_deg / 2))
        cut = np.linspace(-half, half, int(max(801, 24 * 2 * half / du)) | 1)
        cut = np.unique(np.append(cut, u))
        wide = LocalImager(setup, comp, r, 0.0, (-half, half))
        out["bp"] = peak_to_sidelobe_db(wide.image(r, cut)[0])
        check()
        out["bt"] = bearing_pslr_db(setup, r, u, cut)
    return TargetMeasurement(
        id=truth.id, range_m=r, bearing_deg=bearing, peak_db=float(peak), range_error_m=r - r_exp,
        range_error_raw_m=r - truth.image_range_m, bearing_error_deg=bearing - truth.image_cone_deg,
        level_error_db=float(peak - truth.echo_level_db - truth.doppler_loss_db),
        range_pslr_db=out["rp"], range_pslr_theory_db=out["rt"], bearing_pslr_db=out["bp"],
        bearing_pslr_theory_db=out["bt"])


def background_power(setup, comp: Compressed, truth: TargetTruth, *, ranges: int = 40, beams: int = 25,
                     check: Check = never) -> float:
    """Mean |image|^2 around the target but outside its response, uPa^2 (peak).

    Cells lie at least one pulse length away in range, where the compressed echo is exactly
    zero, and in beams around the target, so correlated noise is sampled at the right bearing.
    """
    dr, du, c = setup.range_cell_m, setup.sine_cell, setup.medium.c
    clear = 1.05 * c * setup.plan.pulse.duration / 2 + setup.array.aperture_m / 2
    near = setup.cfg.imaging.min_range_m + clear
    far = setup.cfg.receiver.record_range_m
    k = np.arange(ranges) * dr
    r0 = truth.image_range_m
    r = np.concatenate([r0 + clear + k, r0 - clear - k])
    r = r[(r <= far) & (r >= near)]
    if r.size == 0:
        return float("nan")
    r = np.sort(r[np.argsort(np.abs(r - r0), kind="stable")][:ranges])
    u0 = np.sin(np.radians(truth.image_cone_deg))
    u = u0 + (np.arange(beams) - beams // 2) * du
    u = u[np.abs(u) < 1]
    parts = [q for q in (r[r > r0], r[r < r0]) if q.size]
    cells = []
    for q in parts:
        check()
        im = LocalImager(setup, comp, float(q.mean()), float(np.ptp(q)) / 2 + 0.1 * dr, (float(u.min()), float(u.max())))
        cells.append(np.abs(im.image(q, u)) ** 2)
    g = np.concatenate(cells)
    if len(setup.cfg.targets) > 1:   # the median is not moved by other targets
        return float(np.median(g) / np.log(2))
    return float(g.mean())
