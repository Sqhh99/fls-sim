"""Runs any algorithm of the registry on the compressed data of one ping."""

from __future__ import annotations

import os
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Callable

import numpy as np

from ..config.models import BeamformerConfig, ImagingConfig
from ..processing.beamformer import beamform
from ..processing.matched_filter import Compressed
from ..progress import Check, SimulationCancelled, never
from ..verify.theory import array_weights, taper_weights
from . import adaptive, channels as ch, rows, spectral
from .focus import Focuser
from .registry import ALGORITHMS

Tick = Callable[[float], None]
_ROWS_PER_BLOCK = 64                      # range rows per job of the methods on whole rows
_WORKERS = 8                              # each thread needs its own matrices, and more threads gain almost no time
_SAMPLE_BYTES = 2e6                       # focused samples (complex64) that one thread works on at once


def _parallel(jobs: int, fn: Callable[[int, Check], None], tick: Tick, check: Check = never) -> None:
    """Run ``fn(0..jobs-1, check)`` in parallel. ``tick`` runs in the calling thread.

    Both ``tick`` and ``check`` may raise to cancel. The ``check`` that ``fn`` gets also raises as soon as any other job
    has failed, so a pool never works on after its result is lost. Long jobs must call it often.
    """
    stop = threading.Event()

    def check_all() -> None:
        check()
        if stop.is_set():
            raise SimulationCancelled("another part of the work has stopped")

    def job(i: int) -> None:
        check_all()
        fn(i, check_all)

    pool = ThreadPoolExecutor(max(1, min(jobs, _WORKERS, os.cpu_count() or 1)), thread_name_prefix="beamformer")
    try:
        for done, f in enumerate(as_completed([pool.submit(job, i) for i in range(jobs)]), start=1):
            f.result()
            tick(done / jobs)
    except BaseException:
        stop.set()
        raise
    finally:
        pool.shutdown(wait=True, cancel_futures=True)


def _pieces(count: int, elements: int, halo: int) -> list[tuple[slice, slice]]:
    """Cut ``count`` ranges into pieces that bound the memory of one thread.

    Every piece is given with ``halo`` more ranges on both sides, for methods that average over neighbors, and with the
    part of it to keep.
    """
    step = max(256, int(_SAMPLE_BYTES / (8 * elements)))
    out = []
    for i in range(0, count, step):
        low, high = max(0, i - halo), min(count, i + step + halo)
        out.append((slice(low, high), slice(i - low, min(count, i + step) - low)))
    return out


def _channel_method(method: str, x: np.ndarray, w: np.ndarray, cfg: BeamformerConfig, check: Check) -> np.ndarray:
    if method == "cf":
        return x @ w * ch.coherence_factor(x) ** cfg.cf_exponent
    if method == "gcf":
        return x @ w * ch.generalized_coherence_factor(x, cfg.gcf_cutoff)
    if method == "pcf":
        return x @ w * ch.phase_coherence_factor(x, cfg.pcf_sensitivity)
    if method == "scf":
        return x @ w * ch.sign_coherence_factor(x) ** cfg.scf_exponent
    if method == "wiener":
        return x @ w * ch.wiener_factor(x, cfg.wiener_exponent)
    if method == "dmas":
        return ch.dmas(x)
    if method == "dsdmas":
        return ch.dsdmas(x)
    if method == "pdas":
        return ch.pdas(x, cfg.pdas_root)
    if method == "slsc":
        return ch.slsc(x, cfg.slsc_max_lag, cfg.slsc_kernel, check)
    if method == "nsi":
        return ch.null_subtraction(x, cfg.nsi_offset)
    if method == "lca":
        return ch.low_complexity_adaptive(x, cfg.lca_steering)
    if method == "imap":
        return ch.imap(x, cfg.imap_iterations, check)
    raise ValueError(f"unknown method {method!r}")


def _row_method(method: str, b: np.ndarray, g: np.ndarray, u: np.ndarray, cell: float, cfg: BeamformerConfig,
                check: Check) -> np.ndarray:
    if method == "rl":
        return np.sqrt(rows.richardson_lucy(ch.power(b.astype(complex)), ch.power(g), cfg.rl_iterations, check))
    if method == "clean":
        restore = rows.clean_beam(u, 1.2 * cell * cfg.clean_beam) if cfg.clean_beam > 0 else None
        return rows.clean(b, g, cfg.clean_iterations, cfg.clean_gain, restore, check)
    if method == "iaa":
        return rows.iaa(b, g, cfg.iaa_iterations, check)
    if method == "sbl":
        return rows.sbl(b, g, cfg.sbl_iterations, cfg.sbl_noise_db, check)
    if method == "l1":
        return rows.l1(b, g, cfg.l1_weight, cfg.l1_iterations, check)
    if method == "omp":
        return rows.omp(b, g, cfg.omp_sources, check)
    raise ValueError(f"unknown method {method!r}")


def beamform_image(setup, comp: Compressed, im: ImagingConfig, r: np.ndarray, u: np.ndarray, *,
                   samples: tuple[np.ndarray, float] | None = None, tick: Tick = lambda f: None,
                   check: Check = never) -> np.ndarray:
    """Image (ranges, bearings) with the algorithm ``im.beamformer.method``.

    ``samples`` is the result of ``comp.full()`` when the caller already has it. ``check`` is called from any thread and
    raises to cancel.
    """
    cfg, pos, c = im.beamformer, setup.array.positions_a, setup.medium.c
    algorithm = ALGORITHMS[cfg.method]
    method = algorithm.key
    weights = taper_weights(cfg.shaded_window, cfg.shaded_sll_db, pos) if method == "shaded" else \
        array_weights(im, pos) if algorithm.shaded else np.full(len(pos), 1 / len(pos))
    if method == "fft":
        return spectral.far_field_fft(comp, pos, weights, r, u, c, wideband=cfg.fft_wideband, padding=cfg.fft_padding,
                                      check=check)
    if method == "subband":
        return spectral.subband(comp, pos, setup.tx_a, weights, r, u, c, bands=cfg.subband_count, zones=cfg.subband_zones,
                                tick=tick, check=check)
    z, rate = samples or comp.full()

    def das(progress: Tick) -> np.ndarray:
        return beamform(z, rate, 0.0, pos, setup.tx_a, weights, r, u, c, comp.f_ref, comp.half_pulse,
                        backend=setup.backend, tick=progress, check=check)

    if method in ("das", "shaded"):
        return das(tick)
    out = np.empty((r.size, u.size), np.complex64)

    if method in ("rl", "clean", "iaa", "sbl", "l1", "omp"):
        b = das(lambda f: tick(0.1 * f))
        zones = rows.model_zones(setup, r[0], r[-1])
        edges = rows.range_zones(r[0], r[-1], zones)
        index = np.clip(np.searchsorted(edges, r, side="right") - 1, 0, zones - 1)
        jobs = []
        for i in np.unique(index):
            g = rows.beam_response(setup, rows.zone_center(edges[i], edges[i + 1]), u, weights, check)
            at = np.flatnonzero(index == i)
            jobs += [(g, q) for q in np.array_split(at, max(1, -(-at.size // _ROWS_PER_BLOCK)))]

        def one_block(i: int, check: Check) -> None:
            g, at = jobs[i]
            out[at] = _row_method(method, b[at].T, g, u, setup.sine_cell, cfg, check).T

        _parallel(len(jobs), one_block, lambda f: tick(0.1 + 0.9 * f), check)
        return out

    focus = Focuser(z, rate, pos, setup.tx_a, c, comp.f_ref, comp.half_pulse, numba=setup.backend != "numpy")
    w = weights[focus.order]
    subspace = method in ("mvdr", "apes", "rcb", "esbmv", "music", "esprit")
    spacing = setup.array.mean_spacing_m
    cell_phase = 2 * np.pi * spacing * (u[1] - u[0] if u.size > 1 else setup.sine_cell) / setup.plan.wavelength

    pieces = _pieces(r.size, len(pos), cfg.range_average if subspace else cfg.slsc_kernel if method == "slsc" else 0)

    def one_beam(j: int, check: Check) -> None:
        for at, keep in pieces:
            check()
            x = focus.channels(r[at], u[j])
            y = adaptive.beam(x, method, cfg, cell_phase, check) if subspace else _channel_method(method, x, w, cfg, check)
            out[at.start + keep.start:at.start + keep.stop, j] = y[keep]

    _parallel(u.size, one_beam, tick, check)
    return out
