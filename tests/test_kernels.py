import os
from dataclasses import replace

import numpy as np
import pytest

from conftest import merged
from fls_sim.core.engine import prepare
from fls_sim.core.kernels import ScattererBatch, make_kernel
from fls_sim.core.kernels.backend import _has
from fls_sim.core.progress import CancelToken, SimulationCancelled

BACKENDS = ["numpy"] + (["numba"] if _has("numba") else []) + (["torch"] if _has("torch") else [])


def scene(cfg, rng, velocity=(2.0, 0.5, 0.0), n=40, **sections):
    cfg = merged(cfg, platform={"velocity_ned_mps": velocity}, waveform={"taper": 0.1, **sections.pop("waveform", {})},
                 **sections)
    plan = prepare(cfg).plan
    r, b = rng.uniform(6, 23, n), rng.uniform(-1, 1, n)
    pos = np.stack([r * np.cos(b), r * np.sin(b), np.full(n, 12.0)], 1)
    amp = (rng.normal(size=n) + 1j * rng.normal(size=n)) * r**2 / 200
    v = 2.02 * np.linalg.norm(velocity) / plan.c
    return replace(plan, eta_bounds=(1 - v, 1 + v)), ScattererBatch(pos, np.zeros_like(pos), amp)


def run(method, backend, plan, batch, split=1):
    k = make_kernel(method, backend, "cpu")
    k.begin(plan)
    for idx in np.array_split(np.arange(len(batch)), split):
        vis = None if batch.rx_visible is None else batch.rx_visible[idx]
        k.add(ScattererBatch(batch.pos_w[idx], batch.vel_w[idx], batch.amp[idx], rx_visible=vis))
    return k.finish()


def in_band_error(plan, fast, ref):
    f = (fast.first_bin + np.arange(fast.data.shape[1])) / plan.duration
    band = np.abs(f - plan.pulse.f0) <= plan.pulse.effective_bandwidth / 2
    a = ref.data[:, fast.first_bin:fast.first_bin + f.size][:, band]
    return np.linalg.norm(fast.data[:, band] - a) / np.linalg.norm(a)


@pytest.mark.parametrize("backend", BACKENDS)
@pytest.mark.parametrize("case", [
    {}, {"velocity": (0, 0, 0)}, {"waveform": {"kind": "hfm"}}, {"waveform": {"kind": "cw"}},
    {"array": {"pattern": {"kind": "cosine", "exponent": 1.5}}}, {"array": {"pattern": {"kind": "piston"}}},
    {"compute": {"doppler_model": "exact"}, "velocity": (6, -2, 0)}])
def test_spectral_matches_direct(small, rng, backend, case):
    plan, batch = scene(small, rng, **case)
    assert in_band_error(plan, run("spectral", backend, plan, batch), run("direct", backend, plan, batch)) < 1e-3


@pytest.mark.parametrize("backend", [b for b in BACKENDS if b != "numpy"])
def test_backends_agree_with_numpy(small, rng, backend):
    plan, batch = scene(small, rng)
    batch = replace(batch, rx_visible=rng.integers(0, 256, len(batch)).astype(np.uint8))
    for method in ("direct", "spectral"):
        a, b = run(method, "numpy", plan, batch), run(method, backend, plan, batch)
        assert np.linalg.norm(a.data - b.data) < 1e-4 * np.linalg.norm(a.data)


@pytest.mark.parametrize("backend", BACKENDS)
def test_result_does_not_depend_on_batching(small, rng, backend):
    plan, batch = scene(small, rng)
    a, b = (run("spectral", backend, plan, batch, split=s) for s in (1, 7))
    assert np.abs(a.data - b.data).max() < 1e-9 * np.abs(a.data).max()


def test_tolerance_controls_the_error(small, rng):
    plan, batch = scene(small, rng, environment={"absorption_model": "none"})
    ref = run("direct", BACKENDS[-1], plan, batch)
    err = [in_band_error(plan, run("spectral", BACKENDS[-1], replace(plan, tolerance=t), batch), ref) for t in (1e-2, 1e-4, 1e-6)]
    assert err[0] < 1e-2 and err[1] < 1e-4 and err[2] < 3e-6


def test_true_time_delay_not_a_phase_shift(small, rng):
    """The band edges must steer with their own wavelength: group delay equals geometric delay."""
    plan, batch = scene(small, rng, velocity=(0, 0, 0), n=1, environment={"absorption_model": "none"})
    s = run("spectral", "numpy", plan, batch)
    f = (s.first_bin + np.arange(s.data.shape[1])) / plan.duration
    band = np.abs(f - 100e3) < 9e3
    ratio = s.data[-1, band] * np.conj(s.data[0, band])
    slope = np.polyfit(f[band], np.unwrap(np.angle(ratio)), 1)[0] / (-2 * np.pi)
    d = np.linalg.norm(batch.pos_w[0] - plan.rx_w, axis=1)
    assert slope == pytest.approx((d[-1] - d[0]) / plan.c, abs=2e-9)


def test_gpu_memory_shortage_falls_back_to_the_cpu(small, monkeypatch):
    from fls_sim.core import engine
    from fls_sim.core.kernels.spectral import TorchSpectralKernel

    if not _has("torch"):
        pytest.skip("needs PyTorch")

    def full(self, plan):
        raise MemoryError("the GPU has too little free memory for the element spectra")

    want = engine.simulate(small)
    monkeypatch.setattr(TorchSpectralKernel, "begin", full)
    got = engine.simulate(merged(small, compute={"backend": "torch", "device": "cpu"}))
    assert any("instead" in line for line in got.stats.log)
    assert np.abs(got.adc - want.adc).max() <= 1


def test_beamformer_backends_agree(small, rng):
    from fls_sim.core.processing.beamformer import beamform

    z = (rng.normal(size=(16, 4000)) + 1j * rng.normal(size=(16, 4000))).astype(np.complex64)
    pos = prepare(small).array.positions_a
    r, u = np.linspace(5, 9, 50), np.linspace(-0.8, 0.8, 21)
    ref, *rest = (beamform(z, 3e5, 0.0, pos, np.zeros(3), np.full(16, 1 / 16), r, u, 1500.0, 1e5, 2.5e-3, backend=b)
                  for b in BACKENDS)
    for im in rest:
        assert np.abs(im - ref).max() < 1e-5 * np.abs(ref).max()


def test_two_threads_can_simulate_at_once():
    """Numba's fallback thread layer aborts the process here if parallel loops overlap."""
    import subprocess
    import sys

    code = """
from concurrent.futures import ThreadPoolExecutor
from fls_sim.core.api import warm_up
with ThreadPoolExecutor(3) as pool:
    list(pool.map(lambda _: [warm_up() for _ in range(6)], range(3)))
"""
    env = {**os.environ, "NUMBA_THREADING_LAYER": "workqueue"}
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=env, timeout=300)
    assert out.returncode == 0, out.stderr


@pytest.mark.parametrize("backend", BACKENDS)
def test_single_precision_halves_the_grid_and_keeps_the_echoes(small, rng, backend):
    plan, batch = scene(small, rng)
    k = make_kernel("spectral", backend, "cpu")
    k.begin(replace(plan, single_precision=True))
    assert str(k.acc.dtype).endswith("complex64")
    k.add(batch)
    a, b = run("spectral", backend, plan, batch), k.finish()
    assert np.abs(a.data - b.data).max() < 1e-5 * np.abs(a.data).max()


@pytest.mark.parametrize("backend", [b for b in BACKENDS if b != "torch"])
def test_batches_leave_room_for_the_grid(small, rng, backend):
    plan, _ = scene(small, rng)
    sizes = []
    for cap in (4096, 64):
        k = make_kernel("spectral", backend, "cpu")
        k.begin(replace(plan, memory_cap_mb=cap))
        sizes.append(k.batch_size)
        assert sizes[-1] == 1000 or k.acc.nbytes + 400 * sizes[-1] <= 1e6 * cap
    assert sizes[1] <= sizes[0]


@pytest.mark.parametrize("method", ["direct", "spectral"])
@pytest.mark.parametrize("backend", BACKENDS)
def test_echoes_are_added_in_place(small, rng, backend, method):
    plan, batch = scene(small, rng)
    want = run(method, backend, plan, batch)
    total = np.ones((plan.num_elements, plan.n_syn // 2 + 1), complex)
    k = make_kernel(method, backend, "cpu")
    k.begin(plan)
    k.add(batch)
    k.add_to(total)
    total -= 1
    at = slice(want.first_bin, want.first_bin + want.data.shape[1])
    np.testing.assert_allclose(total[:, at], want.data, atol=1e-9 * max(1.0, np.abs(want.data).max()))
    assert np.abs(np.delete(total, np.r_[at], axis=1)).max(initial=0.0) == 0


@pytest.mark.parametrize("method", ["direct", "spectral"])
@pytest.mark.parametrize("backend", BACKENDS)
def test_kernels_can_be_cancelled(small, rng, backend, method):
    plan, batch = scene(small, rng)
    token = CancelToken()
    k = make_kernel(method, backend, "cpu")
    k.begin(replace(plan, check=token.raise_if_cancelled))
    k.add(batch)
    token.cancel()
    with pytest.raises(SimulationCancelled):
        k.add(batch)
    with pytest.raises(SimulationCancelled):
        k.finish()
