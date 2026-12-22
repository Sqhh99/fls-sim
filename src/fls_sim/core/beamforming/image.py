"""Runs any algorithm of the registry on the compressed data of one ping."""

from __future__ import annotations

import os
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Callable

import numpy as np

from ..config.models import BeamformerConfig, ImagingConfig
from ..processing.beamformer import beamform
from ..processing.matched_filter import Compressed
from ..verify.theory import array_weights, taper_weights
from . import adaptive, channels as ch, rows, spectral
from .focus import Focuser
from .registry import ALGORITHMS

Tick = Callable[[float], None]
_ROWS_PER_BLOCK = 64                      # range rows per matrix batch of the heavy sparse methods


def _parallel(jobs: int, fn: Callable[[int], None], tick: Tick) -> None:
    """Run ``fn(0..jobs-1)`` on all cores. ``tick`` runs in the calling thread and may raise to cancel."""
    with ThreadPoolExecutor(max(1, os.cpu_count() or 1)) as pool:
        waiting = [pool.submit(fn, i) for i in range(jobs)]
        try:
            for done, f in enumerate(as_completed(waiting), start=1):
                f.result()
                tick(done / jobs)
        except BaseException:
            for f in waiting:
                f.cancel()
            raise


def _channel_method(method: str, x: np.ndarray, w: np.ndarray, cfg: BeamformerConfig) -> np.ndarray:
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
        return ch.slsc(x, cfg.slsc_max_lag, cfg.slsc_kernel)
    if method == "nsi":
        return ch.null_subtraction(x, cfg.nsi_offset)
    if method == "lca":
        return ch.low_complexity_adaptive(x, cfg.lca_steering)
    if method == "imap":
        return ch.imap(x, cfg.imap_iterations)
    raise ValueError(f"unknown method {method!r}")


def _row_method(method: str, b: np.ndarray, g: np.ndarray, u: np.ndarray, cell: float, cfg: BeamformerConfig) -> np.ndarray:
    if method == "rl":
        return np.sqrt(rows.richardson_lucy(ch.power(b.astype(complex)), ch.power(g), cfg.rl_iterations))
    if method == "clean":
        restore = rows.clean_beam(u, 1.2 * cell * cfg.clean_beam) if cfg.clean_beam > 0 else None
        return rows.clean(b, g, cfg.clean_iterations, cfg.clean_gain, restore)
    if method == "iaa":
        return rows.iaa(b, g, cfg.iaa_iterations)
    if method == "sbl":
        return rows.sbl(b, g, cfg.sbl_iterations, cfg.sbl_noise_db)
    if method == "l1":
        return rows.l1(b, g, cfg.l1_weight, cfg.l1_iterations)
    if method == "omp":
        return rows.omp(b, g, cfg.omp_sources)
    raise ValueError(f"unknown method {method!r}")


def beamform_image(setup, comp: Compressed, im: ImagingConfig, r: np.ndarray, u: np.ndarray, *,
                   samples: tuple[np.ndarray, float] | None = None, tick: Tick = lambda f: None) -> np.ndarray:
    """Image (ranges, bearings) with the algorithm ``im.beamformer.method``.

    ``samples`` is the result of ``comp.full()`` when the caller already has it.
    """
    cfg, pos, c = im.beamformer, setup.array.positions_a, setup.medium.c
    algorithm = ALGORITHMS[cfg.method]
    method = algorithm.key
    weights = taper_weights(cfg.shaded_window, cfg.shaded_sll_db, pos) if method == "shaded" else \
        array_weights(im, pos) if algorithm.shaded else np.full(len(pos), 1 / len(pos))
    if method == "fft":
        return spectral.far_field_fft(comp, pos, weights, r, u, c, wideband=cfg.fft_wideband, padding=cfg.fft_padding)
    if method == "subband":
        return spectral.subband(comp, pos, setup.tx_a, weights, r, u, c, bands=cfg.subband_count, zones=cfg.subband_zones,
                                tick=tick)
    z, rate = samples or comp.full()

    def das(progress: Tick) -> np.ndarray:
        return beamform(z, rate, 0.0, pos, setup.tx_a, weights, r, u, c, comp.f_ref, comp.half_pulse,
                        backend=setup.backend, tick=progress)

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
            g = rows.beam_response(setup, rows.zone_center(edges[i], edges[i + 1]), u, weights)
            at = np.flatnonzero(index == i)
            jobs += [(g, q) for q in np.array_split(at, max(1, -(-at.size // _ROWS_PER_BLOCK)))]

        def one_block(i: int) -> None:
            g, at = jobs[i]
            out[at] = _row_method(method, b[at].T, g, u, setup.sine_cell, cfg).T

        _parallel(len(jobs), one_block, lambda f: tick(0.1 + 0.9 * f))
        return out

    focus = Focuser(z, rate, pos, setup.tx_a, c, comp.f_ref, comp.half_pulse, numba=setup.backend != "numpy")
    w = weights[focus.order]
    subspace = method in ("mvdr", "apes", "rcb", "esbmv", "music", "esprit")
    spacing = setup.array.mean_spacing_m
    cell_phase = 2 * np.pi * spacing * (u[1] - u[0] if u.size > 1 else setup.sine_cell) / setup.plan.wavelength

    def one_beam(j: int) -> None:
        x = focus.channels(r, u[j])
        out[:, j] = adaptive.beam(x, method, cfg, cell_phase) if subspace else _channel_method(method, x, w, cfg)

    _parallel(u.size, one_beam, tick)
    return out
