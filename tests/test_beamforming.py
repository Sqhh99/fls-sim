"""Every imaging algorithm against a brute-force formula, a known identity or a scene with a known answer."""

from __future__ import annotations

import threading
import time
from concurrent.futures import ThreadPoolExecutor
from typing import get_args

import numpy as np
import pytest
from scipy.signal import windows

from fls_sim.core.beamforming import adaptive as ad, channels as ch, image as image_module, rows, spectral
from fls_sim.core.beamforming.focus import Focuser
from fls_sim.core.beamforming.registry import ALGORITHMS, algorithms_using
from fls_sim.core.config import SimConfig
from fls_sim.core.config.models import BeamformerConfig, BeamformerMethod
from fls_sim.core.config.presets import golden_reference
from fls_sim.core.engine import prepare, simulate
from fls_sim.core.processing.imaging import form_image, form_images
from fls_sim.core.processing.matched_filter import compress
from fls_sim.core.progress import CancelToken, SimulationCancelled
from fls_sim.core.verify.theory import array_weights, taper_weights

M = 16
RNG = np.random.default_rng(3)


def noise(points: int = 7, m: int = M) -> np.ndarray:
    return RNG.normal(size=(points, m)) + 1j * RNG.normal(size=(points, m))


def wave(cells: float, m: int = M) -> np.ndarray:
    """Plane wave ``cells`` resolution cells beside the look direction."""
    return np.exp(2j * np.pi * cells * (np.arange(m) - (m - 1) / 2) / m)[None]


# --------------------------------------------------------------------------- registry

def test_registry_and_configuration_agree():
    assert set(get_args(BeamformerMethod)) == set(ALGORITHMS)
    used = {p for a in ALGORITHMS.values() for p in a.params}
    assert used == set(BeamformerConfig.model_fields) - {"method"}
    assert algorithms_using("rl_iterations") == {"rl"}
    assert ALGORITHMS["das"].name and BeamformerConfig().method == "das"


# --------------------------------------------------------------------------- windows

@pytest.mark.parametrize("m", [9, 32, 65, 128])
@pytest.mark.parametrize("sll", [25.0, 60.0])
def test_chebyshev_matches_scipy(m, sll):
    pos = np.zeros((m, 3))
    pos[:, 1] = np.arange(m)
    want = windows.chebwin(m, sll)
    np.testing.assert_allclose(taper_weights("chebyshev", sll, pos), want / want.sum(), atol=1e-10)


@pytest.mark.parametrize("kind", ["chebyshev", "taylor"])
def test_window_reaches_its_sidelobe_level(kind):
    pos = np.zeros((64, 3))
    pos[:, 1] = np.arange(64)
    pattern = 20 * np.log10(np.abs(np.fft.fft(taper_weights(kind, 40.0, pos), 8192)[:4096]) + 1e-12)
    null = np.flatnonzero(np.diff(pattern) > 0)[0]
    assert pattern[null:].max() == pytest.approx(-40, abs=0.05 if kind == "chebyshev" else 1.5)


# --------------------------------------------------------------------------- sums over the elements

def test_every_channel_method_returns_an_ideal_echo_unchanged():
    a = 3.0 * np.exp(0.7j)
    x = np.full((4, M), a)
    for y in (ch.dmas(x), ch.dsdmas(x)):                       # the phase of a product of two roots is that of the echo
        np.testing.assert_allclose(np.abs(y), 3.0)
    np.testing.assert_allclose(ch.pdas(x, 3.0), a)
    np.testing.assert_allclose(ch.imap(x, 3), a)
    np.testing.assert_allclose(ch.low_complexity_adaptive(x, 0.5), a)
    np.testing.assert_allclose(ch.null_subtraction(x, 0.1), 3.0)
    for f in (ch.coherence_factor(x), ch.generalized_coherence_factor(x, 2), ch.phase_coherence_factor(x, 1.0),
              ch.sign_coherence_factor(x), ch.wiener_factor(x, 0.5), ch.slsc(x, 5, 1)):
        np.testing.assert_allclose(f, 1.0)


def test_channel_methods_stay_finite_without_signal():
    x = np.zeros((3, M), complex)
    for y in (ch.coherence_factor(x), ch.generalized_coherence_factor(x, 1), ch.phase_coherence_factor(x, 1.0),
              ch.sign_coherence_factor(x), ch.wiener_factor(x, 0.5), ch.dmas(x), ch.dsdmas(x), ch.pdas(x, 2.0),
              ch.slsc(x, 4, 1), ch.null_subtraction(x, 0.2), ch.imap(x, 2), ch.low_complexity_adaptive(x, 0.5)):
        np.testing.assert_array_equal(y, 0)


def test_coherence_factors():
    x = noise()
    cf = np.array([abs(sum(row)) ** 2 / (M * sum(abs(v) ** 2 for v in row)) for row in x])
    np.testing.assert_allclose(ch.coherence_factor(x), cf)
    np.testing.assert_allclose(ch.generalized_coherence_factor(x, 0), cf)
    np.testing.assert_allclose(ch.wiener_factor(x, 1.0), cf)
    np.testing.assert_allclose(ch.generalized_coherence_factor(x, M), 1.0)
    # Two cells aside all energy sits in bin 2 of the spatial spectrum.
    np.testing.assert_allclose(ch.generalized_coherence_factor(wave(2), 1), 0, atol=1e-12)
    np.testing.assert_allclose(ch.generalized_coherence_factor(wave(2), 2), 1)


def test_wiener_exponent_zero_is_one_imap_iteration():
    x = noise()
    np.testing.assert_allclose(x.mean(1) * ch.wiener_factor(x, 0.0), ch.imap(x, 1))


def test_phase_coherence_is_zero_for_uniform_phases_and_ignores_phase_wrap():
    assert ch.phase_coherence_factor(wave(1, 256), 1.0)[0] == pytest.approx(0, abs=0.01)
    near_pi = np.exp(1j * (np.pi + 0.1 * np.where(np.arange(M) % 2, 1, -1)))[None]
    assert ch.phase_coherence_factor(near_pi, 1.0)[0] == pytest.approx(1 - 0.1 / (np.pi / np.sqrt(3)), rel=1e-6)
    np.testing.assert_allclose(ch.phase_coherence_factor(noise(), 0.0), 1.0)


def test_sign_coherence_counts_signs():
    x = np.ones((1, M), complex)
    x[0, :4] = -1
    b = (M - 8) / M
    assert ch.sign_coherence_factor(x)[0] == pytest.approx(1 - np.sqrt(1 - b * b))


def test_dmas_equals_the_sum_over_pairs():
    x = noise()
    want = [sum(row[i] * row[j] / np.sqrt(abs(row[i] * row[j])) for i in range(M) for j in range(i + 1, M)) for row in x]
    np.testing.assert_allclose(ch.dmas(x), 2 * np.array(want) / (M * (M - 1)))


def test_double_stage_dmas_equals_the_sum_over_pairs():
    x = noise(3)

    def root(v):
        return v / np.sqrt(abs(v))

    for row, got in zip(x, ch.dsdmas(x)):
        s = [root(v) for v in row]
        t = [root(sum(s[i] * s[j] for j in range(i + 1, M))) for i in range(M - 1)]
        ideal = [np.sqrt(M - 1 - i) for i in range(M - 1)]
        pairs = [(i, j) for i in range(M - 1) for j in range(i + 1, M - 1)]
        assert got == pytest.approx(sum(t[i] * t[j] for i, j in pairs) / sum(ideal[i] * ideal[j] for i, j in pairs))


def test_pdas():
    x = noise()
    np.testing.assert_allclose(ch.pdas(x, 1.0), x.mean(1))
    y = np.mean([np.abs(v) ** (1 / 3) * np.exp(1j * np.angle(v)) for v in x.T], axis=0)
    np.testing.assert_allclose(ch.pdas(x, 3.0), np.abs(y) ** 3 * np.exp(1j * np.angle(y)))


def test_slsc_equals_its_definition():
    x = noise(9)
    p, half, total = 4, 1, 0.0
    part = x[p - half:p + half + 1]
    for lag in (1, 2, 3):
        rho = [np.sum(part[:, i] * part[:, i + lag].conj()).real
               / np.sqrt(np.sum(abs(part[:, i]) ** 2) * np.sum(abs(part[:, i + lag]) ** 2)) for i in range(M - lag)]
        total += np.mean(rho) / 3
    assert ch.slsc(x, 3, half)[p] == pytest.approx(max(total, 0))


def test_null_subtraction_is_never_above_delay_and_sum():
    x = noise(200)
    y = ch.null_subtraction(x, 0.3)
    assert (y >= -1e-12).all() and (y <= np.abs(x.mean(1)) + 1e-12).all()
    assert ch.null_subtraction(wave(0.5), 0.05)[0] < 0.2 * abs(wave(0.5).mean())


def test_low_complexity_adaptive_picks_the_smallest_output():
    x, w = noise(50), ch.adaptive_windows(M, 0.5)
    np.testing.assert_allclose(w.sum(1), 1)
    np.testing.assert_allclose(np.abs(ch.low_complexity_adaptive(x, 0.5)), np.abs(x @ w.T).min(1))


# --------------------------------------------------------------------------- covariance methods

def brute_covariance(x: np.ndarray, length: int, fb: bool) -> np.ndarray:
    parts = [x[k:k + length] for k in range(x.size - length + 1)]
    r = sum(np.outer(v, v.conj()) for v in parts) / len(parts)
    return (r + r[::-1, ::-1].conj()) / 2 if fb else r


@pytest.mark.parametrize("fb", [True, False])
@pytest.mark.parametrize("length", [2, 8, 13, 16])
def test_smoothed_covariance(length, fb):
    x = noise()
    np.testing.assert_allclose(ad.smoothed_covariance(x, length, fb), [brute_covariance(v, length, fb) for v in x], atol=1e-12)
    np.testing.assert_allclose(ad.subarray_mean(x, length),
                               [np.mean([v[k:k + length] for k in range(M - length + 1)], axis=0) for v in x], atol=1e-12)


def test_grouping_averages_neighbors():
    x = noise(3, 10)
    np.testing.assert_allclose(ad.group_channels(x, 4), np.stack([x[:, i:i + 3].mean(1) for i in (0, 3, 6, 9)], 1))
    assert ad.group_channels(x, 10) is x


def covariance(x, length=8):
    return ad.subarray_mean(x, length), ad.smoothed_covariance(x, length)


def test_mvdr_equals_the_textbook_formula():
    x = noise()
    g, r = covariance(x)
    for i, y in enumerate(ad.mvdr(g, r, 0.05)):
        loaded = r[i] + 0.05 * np.trace(r[i]).real / 8 * np.eye(8)
        inv = np.linalg.inv(loaded)
        w = inv @ np.ones(8) / (np.ones(8) @ inv @ np.ones(8))
        assert w.sum() == pytest.approx(1)
        assert y == pytest.approx(w.conj() @ g[i])


def test_limits_of_the_adaptive_methods():
    x = noise()
    g, r = covariance(x)
    np.testing.assert_allclose(ad.mvdr(g, r, 1e9), g.mean(1), rtol=1e-6)
    np.testing.assert_allclose(ad.esbmv(g, r, 0.05, 0.0), ad.mvdr(g, r, 0.05))
    echo = ad.echo_covariance(g, True)
    np.testing.assert_allclose(ad.apes(g, r, 0 * echo, 0.05), ad.mvdr(g, r, 0.05))
    unit = np.full((2, M), 2j)
    g, r = covariance(unit)
    for y in (ad.mvdr(g, r, 0.1), ad.apes(g, r, ad.echo_covariance(g, True), 0.1), ad.esbmv(g, r, 0.1, 0.5),
              ad.robust_capon(g, r, 0.05)):
        np.testing.assert_allclose(y, 2j, rtol=1e-6)


def test_robust_capon_solves_its_constrained_problem():
    x = noise()
    _, r = covariance(x)
    eps, one = 0.1 * 8, np.ones(8)
    for ri in r:
        # Steering vector on the boundary of the sphere that minimizes a^H R^-1 a, by bisection on the multiplier.
        def steer(mu):
            return one - np.linalg.solve(np.eye(8) + mu * ri, one)
        lo, hi = 0.0, 1e9
        for _ in range(200):
            mid = (lo + hi) / 2
            lo, hi = (mid, hi) if np.linalg.norm(steer(mid) - one) ** 2 > eps else (lo, mid)
        a = steer(hi)
        a *= np.sqrt(8) / np.linalg.norm(a)
        w = np.linalg.solve(ri, a) / (a.conj() @ np.linalg.solve(ri, a))
        got = np.array([ad.robust_capon(e[None], ri[None], 0.1)[0] for e in np.eye(8)])
        np.testing.assert_allclose(got, w.conj(), rtol=1e-5)


def test_music_peaks_at_the_echoes():
    snap = wave(1.5) + 1j * wave(-2.0) + 1e-3 * noise(1)
    looks = np.arange(-6, 6.01, 0.25)
    p = np.array([ad.music(ad.smoothed_covariance(snap * wave(-u), 10), 2)[0] for u in looks])
    top = looks[1:-1][(p[1:-1] > p[:-2]) & (p[1:-1] > p[2:]) & (p[1:-1] > 0.1 * p.max())]
    np.testing.assert_allclose(top, [-2.0, 1.5])
    assert p.min() >= 1


def test_esprit_finds_directions_and_amplitudes():
    snap = 2 * wave(1.3) + 1j * wave(-0.9)
    g, r = covariance(snap, 9)
    step, amp = ad.esprit(g, r, 2)
    order = np.argsort(step[0])
    np.testing.assert_allclose(step[0, order] * M / (2 * np.pi), [-0.9, 1.3], atol=1e-6)
    # The mean subarray is seen through the pattern of the subarray positions.
    n = np.arange(M - 9 + 1) - (M - 9) / 2
    seen = [a * np.exp(2j * np.pi * c * n / M).mean() for a, c in ((1j, -0.9), (2, 1.3))]
    np.testing.assert_allclose(amp[0, order], seen, atol=1e-4)


# --------------------------------------------------------------------------- scenes with known answers

CELL = 2 / 64


def scene(us, *, amplitudes=None, **beamformer) -> SimConfig:
    d = golden_reference().model_dump()
    d["array"]["num_elements"] = 64
    d["transmitter"]["source_level_db"] = 200.0                       # noise far below the sidelobes
    d["targets"] = [{"id": f"T{i}", "position_ned_m": (40 * np.sqrt(1 - u * u), 40 * u, 10.0), "target_strength_db": -10.0}
                    for i, u in enumerate(us)]
    d["receiver"]["record_range_m"] = 45.0
    d["imaging"].update(min_range_m=39.0, max_range_m=41.0, num_beams=128, sector_deg=60.0)
    d["imaging"]["beamformer"].update(beamformer)
    return SimConfig.model_validate(d)


U0 = float(np.linspace(-0.5, 0.5, 128)[95])          # on the grid, about 14 degrees to starboard
PAIR = (U0 - 0.5 * CELL, U0 + 0.5 * CELL)            # one resolution cell apart


@pytest.fixture(scope="module")
def single():
    cfg = scene([U0])
    ping = simulate(cfg)
    return cfg, ping, {im.method: im for im in form_images(ping, cfg, ALGORITHMS)}


@pytest.fixture(scope="module")
def pair():
    cfg = scene(PAIR, diagonal_loading=0.01)
    ping = simulate(cfg)
    return cfg, ping, {im.method: im for im in form_images(ping, cfg, ALGORITHMS)}


@pytest.mark.parametrize("key", ALGORITHMS)
def test_one_echo_has_the_right_place_and_level(key, single):
    cfg, ping, images = single
    im, truth = images[key], ping.truth.targets[0]
    assert np.isfinite(im.data).all() and im.elapsed_s > 0
    level = im.level_db()
    i, j = np.unravel_index(np.argmax(level), level.shape)
    assert abs(im.range_m[i] - truth.image_range_m) < (0.12 if key == "music" else 0.02)
    assert abs(im.sin_bearing[j] - U0) < 0.008 + 1e-9
    if im.calibrated:
        assert level[i, j] == pytest.approx(truth.echo_level_db, abs=1.5)


RESOLVES = ("esbmv", "esprit", "iaa", "l1", "music", "mvdr", "sbl")


def dip(im) -> float:
    """Level between the two echoes below the weaker of them, in dB."""
    i = int(np.argmin(np.abs(im.range_m - 40.0)))
    cut, u = im.level_db()[i], im.sin_bearing
    at = [cut[np.abs(u - v) <= 0.006].max() for v in PAIR]
    return min(at) - cut[np.abs(u - U0) <= 0.004].min()


@pytest.mark.parametrize("key", RESOLVES)
def test_high_resolution_methods_separate_what_delay_and_sum_cannot(key, pair):
    images = pair[2]
    assert dip(images["das"]) < 1
    assert dip(images[key]) > 3


@pytest.mark.parametrize("key", [k for k in ALGORITHMS if k not in ("das", "shaded", "fft", "subband", "gcf", "slsc", "scf", "wiener", "imap")])
def test_main_lobe_is_narrower_than_delay_and_sum(key, single):
    def beams_above_half(im):
        cut = np.abs(im.data[int(np.argmin(np.abs(im.range_m - 40.0)))])
        return np.sum(cut > cut.max() / 2)

    assert beams_above_half(single[2][key]) < beams_above_half(single[2]["das"])


@pytest.mark.parametrize("key", ["shaded", "cf", "gcf", "pcf", "scf", "wiener", "dmas", "dsdmas", "pdas", "nsi", "rl", "clean",
                                 "lca", "mvdr", "apes", "rcb", "esbmv", "esprit", "imap", "iaa", "sbl", "l1", "omp"])
def test_sidelobes_are_below_delay_and_sum(key, single):
    images = single[2]

    def sidelobe(im):
        i = int(np.argmin(np.abs(im.range_m - 40.0)))
        cut = im.level_db()[i]
        return cut[np.abs(im.sin_bearing - U0) > 2.2 * CELL].max() - cut.max()

    assert sidelobe(images[key]) < sidelobe(images["das"]) - (0.5 if key == "gcf" else 3)


# --------------------------------------------------------------------------- focusing and the frequency domain

def test_focused_elements_add_up_to_delay_and_sum(single):
    cfg, ping, images = single
    setup, comp, das = prepare(cfg), compress(ping, cfg), images["das"]
    z, rate = comp.full()
    pytest.importorskip("numba")
    args = (z, rate, setup.array.positions_a, setup.tx_a, setup.medium.c, comp.f_ref, comp.half_pulse)
    fast, slow = Focuser(*args), Focuser(*args, numba=False)
    for j in (10, 95):
        a, b = (f.channels(das.range_m, das.sin_bearing[j]) for f in (fast, slow))
        peak = np.abs(das.data).max()
        np.testing.assert_allclose(a, b, atol=1e-3 * peak)
        np.testing.assert_allclose(a.mean(1), das.data[:, j], atol=1e-3 * peak)


def test_focused_elements_are_zero_outside_the_record(single):
    cfg, ping, _ = single
    setup, comp = prepare(cfg), compress(ping, cfg)
    z, rate = comp.full()
    for fast in (True, False):
        f = Focuser(z, rate, setup.array.positions_a, setup.tx_a, setup.medium.c, comp.f_ref, comp.half_pulse, numba=fast)
        np.testing.assert_array_equal(f.channels(np.array([1e4]), 0.0), 0)


def test_subbands_converge_to_delay_and_sum(single):
    cfg, ping, images = single
    das = images["das"].data

    def error(**kw):
        c = scene([U0], **kw)
        return np.abs(form_images(ping, c, ["subband"])[0].data - das).max() / np.abs(das).max()

    assert error(subband_count=4096, subband_zones=4) < 0.01
    assert error(subband_count=1, subband_zones=4) > 0.05


def test_far_field_fft_is_right_far_away_and_blurred_nearby():
    def loss(r):
        d = scene([0.0]).model_dump()
        d["targets"][0]["position_ned_m"] = (r, 0.0, 10.0)
        d["imaging"].update(min_range_m=r - 0.5, max_range_m=r + 0.5)
        cfg = SimConfig.model_validate(d)
        das, fft = form_images(simulate(cfg), cfg, ["das", "fft"])
        return das.level_db().max() - fft.level_db().max()

    assert abs(loss(40.0)) < 0.3
    assert loss(1.5) > 2


def test_fft_needs_an_even_line():
    line = np.zeros((8, 3))
    line[:, 1] = np.arange(8) * 0.1
    assert spectral.is_even_line(line) and spectral.is_even_line(line[::-1])
    bent = line.copy()
    bent[3, 0] = 0.02
    uneven = line.copy()
    uneven[3, 1] += 0.02
    assert not spectral.is_even_line(bent) and not spectral.is_even_line(uneven) and not spectral.is_even_line(line[:1])


# --------------------------------------------------------------------------- methods on range rows

@pytest.fixture(scope="module")
def model():
    cfg = scene([U0])
    setup = prepare(cfg)
    u = np.linspace(-0.5, 0.5, 128)
    return u, rows.beam_response(setup, 40.0, u, array_weights(cfg.imaging, setup.array.positions_a))


def test_beam_response_equals_the_image_of_an_echo(single, model):
    _, _, images = single
    das, (_, g) = images["das"], model
    i = int(np.argmin(np.abs(das.range_m - 40.0)))
    row = das.data[i] / das.data[i, 95]
    np.testing.assert_allclose(np.abs(row), np.abs(g[:, 95]), atol=0.01)
    np.testing.assert_allclose(g, g.conj().T, atol=1e-12)
    np.testing.assert_allclose(np.diag(g), 1, atol=1e-12)


def spikes(where, values, n=128):
    s = np.zeros((n, 1), complex)
    s[list(where), 0] = values
    return s


def test_richardson_lucy_keeps_power_and_sharpens(model):
    _, g = model
    response = np.abs(g) ** 2
    s = np.abs(spikes((40, 95), (1.0, 2.0))) ** 2
    p = response @ s
    q = rows.richardson_lucy(p, response, 200)
    assert (q >= 0).all()
    assert (response.sum(0) @ q)[0] == pytest.approx(p.sum(), rel=1e-9)
    assert q[95, 0] == pytest.approx(4.0, rel=0.15) and np.argmax(q) == 95


def test_clean_finds_components_and_stays_consistent(model):
    u, g = model
    s = spikes((40, 95), (1.0, 2j))
    b = g @ s
    np.testing.assert_allclose(rows.clean(b, g, 400, 0.3, None), s, atol=0.01)
    np.testing.assert_allclose(rows.clean(b, g, 0, 0.3, None), b)
    beam = rows.clean_beam(u, CELL)
    assert np.interp(CELL / 2, u - u[60], beam[:, 60]) == pytest.approx(0.5, abs=0.02)


def test_whitening_makes_beam_noise_white(model):
    _, g = model
    t, a = rows.whitening(g)
    np.testing.assert_allclose(t @ g @ t.conj().T, np.eye(t.shape[0]), atol=1e-9)
    np.testing.assert_allclose(t @ g, a, atol=1e-9)


@pytest.mark.parametrize("solve", [lambda b, g: rows.iaa(b, g, 15), lambda b, g: rows.sbl(b, g, 60, -40.0),
                                   lambda b, g: rows.omp(b, g, 2)], ids=["iaa", "sbl", "omp"])
def test_sparse_methods_recover_two_echoes(solve, model):
    _, g = model
    s = spikes((60, 95), (1.0, 2j))
    np.testing.assert_allclose(solve(g @ s, g), s, atol=0.05)


def test_l1_solution_is_optimal(model):
    _, g = model
    b = g @ spikes((60, 95), (1.0, 2j)) + 0.02 * g @ noise(1, 128).T
    s = rows.l1(b, g, 0.1, 5000)
    gradient, lam = b - g @ s, 0.1 * np.abs(b).max()
    assert np.abs(gradient).max() <= lam * 1.01                       # Karush-Kuhn-Tucker conditions
    on = np.abs(s) > 1e-3
    np.testing.assert_allclose(gradient[on], lam * s[on] / np.abs(s[on]), atol=0.02 * lam)
    assert 2 <= on.sum() < 20


def test_rows_are_independent(model):
    _, g = model
    b = g @ np.hstack([spikes((60, 95), (1.0, 2j)), spikes((20,), (5.0,)), np.zeros((128, 1))])
    for f in (lambda b: rows.richardson_lucy(np.abs(b) ** 2, np.abs(g) ** 2, 5), lambda b: rows.clean(b, g, 10, 0.3, None),
              lambda b: rows.iaa(b, g, 3), lambda b: rows.sbl(b, g, 3, -20.0), lambda b: rows.l1(b, g, 0.1, 20),
              lambda b: rows.omp(b, g, 3)):
        both = f(b)
        assert np.isfinite(both).all() and np.abs(both[:, 2]).max() == 0
        for k in range(2):
            np.testing.assert_allclose(both[:, k:k + 1], f(b[:, k:k + 1]), atol=2e-6)


# --------------------------------------------------------------------------- running them

def test_form_image_uses_the_configured_method(single):
    cfg, ping, images = single
    im = form_image(ping, scene([U0], method="cf", cf_exponent=0.0))
    assert im.method == "cf"
    np.testing.assert_allclose(im.data, images["das"].data, atol=1e-3 * np.abs(images["das"].data).max())


def test_images_without_a_level_are_marked(single):
    images = single[2]
    assert {k for k, im in images.items() if not im.calibrated} == {"slsc", "music"}
    assert images["slsc"].level_db().max() == pytest.approx(0, abs=0.1)


def test_comparison_reports_progress_and_can_be_cancelled(single):
    cfg, ping, _ = single
    seen, done, token = [], [], CancelToken()

    def on_image(im):
        done.append(im.method)
        token.cancel()

    with pytest.raises(SimulationCancelled):
        form_images(ping, cfg, ["das", "mvdr", "cf"], progress=lambda e: seen.append(e.fraction), cancel=token, on_image=on_image)
    assert done == ["das"] and seen == sorted(seen)
    with pytest.raises(ValueError, match="unknown beamformer"):
        form_images(ping, cfg, ["nope"])


@pytest.mark.parametrize("key", ["cf", "mvdr", "rl"])
def test_numpy_backend_gives_the_same_image(key, single):
    _, ping, images = single
    cfg = scene([U0]).model_copy(deep=True)
    cfg.compute.backend = "numpy"
    im = form_images(ping, cfg, [key])[0]
    np.testing.assert_allclose(im.data, images[key].data, atol=3e-3 * np.abs(images[key].data).max())


def test_tiny_arrays_and_images_work():
    for m in (1, 2, 3, 5):
        d = scene([U0]).model_dump()
        d["array"]["num_elements"] = m
        d["imaging"].update(num_beams=2, min_range_m=39.9, max_range_m=40.1)
        cfg = SimConfig.model_validate(d)
        for im in form_images(simulate(cfg), cfg, ALGORITHMS if m > 1 else ["das"]):
            assert np.isfinite(im.data).all(), (im.method, m)
        if m == 1:
            with pytest.raises(ValueError, match="at least 2 elements"):
                form_images(simulate(cfg), cfg, ["mvdr"])


# --------------------------------------------------------------------------- memory and cancelling

def test_pieces_of_work_do_not_change_the_image(single, monkeypatch):
    """The blocks that bound the memory of a thread overlap where a method averages over ranges."""
    _, ping, _ = single
    cfg = scene([U0], range_average=3, slsc_kernel=4)
    cfg.imaging.max_range_m = 43.0                               # more ranges than fit into one piece
    methods = ["cf", "slsc", "mvdr", "apes", "iaa", "sbl"]
    want = form_images(ping, cfg, methods)
    assert want[0].range_m.size > 300
    monkeypatch.setattr(image_module, "_SAMPLE_BYTES", 1)
    monkeypatch.setattr(ad, "_MATRIX_BYTES", 1)
    monkeypatch.setattr(rows, "_MATRIX_BYTES", 5e5)
    for a, b in zip(want, form_images(ping, cfg, methods)):
        np.testing.assert_allclose(b.data, a.data, atol=1e-6 * np.abs(a.data).max(), err_msg=a.method)


def test_samples_exist_only_while_a_method_needs_them(single, monkeypatch):
    from fls_sim.core.processing import imaging

    cfg, ping, images = single
    seen = []

    def spy(*args, samples, **more):
        seen.append(samples is not None)
        return image_module.beamform_image(*args, samples=samples, **more)

    monkeypatch.setattr(imaging, "beamform_image", spy)
    got = []
    assert form_images(ping, cfg, ["fft", "das", "subband"], on_image=got.append, keep=False) == []
    assert seen == [False, True, False]
    for im in got:
        assert np.array_equal(im.data, images[im.method].data)


def test_parallel_work_stops_when_cancelled_or_broken():
    """The jobs end only because their check raises. A pool that waits for them to finish would hang here."""
    token, running = CancelToken(), threading.Event()

    def endless(i, check):
        running.set()
        while True:
            check()
            time.sleep(1e-3)

    def broken(i, check):
        if i == 0:
            raise ZeroDivisionError
        endless(i, check)

    def cancel():
        running.wait()
        token.cancel()

    def attempt(fn, error, check):
        with pytest.raises(error):
            image_module._parallel(100, fn, lambda f: None, check)

    with ThreadPoolExecutor(3) as pool:
        for work in (pool.submit(attempt, endless, SimulationCancelled, token.raise_if_cancelled), pool.submit(cancel),
                     pool.submit(attempt, broken, ZeroDivisionError, lambda: None)):
            work.result(timeout=30)


SLOW = {"mvdr": {}, "esbmv": {}, "rcb": {}, "music": {}, "esprit": {}, "imap": {"imap_iterations": 20},
        "rl": {"rl_iterations": 500}, "clean": {"clean_iterations": 5000}, "iaa": {"iaa_iterations": 50},
        "sbl": {"sbl_iterations": 200}, "l1": {"l1_iterations": 5000}, "omp": {"omp_sources": 64},
        "slsc": {"slsc_max_lag": 63}, "subband": {}, "fft": {}}


@pytest.mark.parametrize("key", SLOW)
def test_every_slow_method_checks_for_a_cancel_all_the_time(key, single):
    """The longest stretch without a check, in any thread, is what a user waits for after pressing Cancel."""
    _, ping, _ = single
    cfg = scene([U0], adaptive_channels=64, **SLOW[key])
    cfg.imaging.min_range_m = 20.0

    class Watch(CancelToken):
        def __init__(self):
            super().__init__()
            self.last, self.longest, self.count = {}, 0.0, 0

        def raise_if_cancelled(self):
            now, me = time.perf_counter(), threading.get_ident()
            if me != threading.main_thread().ident:              # that one also waits for the others
                self.longest = max(self.longest, now - self.last.get(me, now))
                self.last[me] = now
            self.count += 1
            if self.count > 3000:                                # enough was seen
                self.cancel()
            super().raise_if_cancelled()

    token = Watch()
    try:
        form_images(ping, cfg, [key], cancel=token)
    except SimulationCancelled:
        pass
    assert token.count > (3 if key == "fft" else 30) and token.longest < 1.0
