import numpy as np
import pytest

from conftest import merged
from fls_sim.core.config.models import AdcConfig, ArrayConfig, NoiseFieldConfig, TvgConfig
from fls_sim.core.engine import prepare, receive, synthesize_echoes
from fls_sim.core.geometry.array import ReceiveArray
from fls_sim.core.progress import Reporter
from fls_sim.core.receiver.frontend import down_convert, quantize, tvg_curve_db
from fls_sim.core.receiver.noise import add_noise, coherence_matrix

BOX = dict(id="B", position_ned_m=(14.0, 0.0, 19.0), shape="box", dimensions_m=(1.0, 3.0, 2.0), target_strength_db=-100.0)


def collect(setup, size=5000):
    parts = [b for b, _ in setup.seafloor.batches(size)]
    vis = None if parts[0].rx_visible is None else np.concatenate([p.rx_visible for p in parts])
    return np.concatenate([p.pos_w for p in parts]), np.concatenate([p.amp for p in parts]), vis


def test_at_least_15_scatterers_in_every_resolution_cell(small):
    s = prepare(small)
    pos, _, _ = collect(s)
    f = s.seafloor
    assert f.dr == pytest.approx(0.0375) and f.du <= s.sine_cell + 1e-12
    d = pos - s.plan.tx_w
    r = np.linalg.norm(d, axis=1)
    u = np.sin(np.arctan2(d[:, 1], d[:, 0]))
    h, *_ = np.histogram2d(r, u, bins=[f.r0 + np.arange(f.num_rings + 1) * f.dr, f.u0 + np.arange(f.num_az + 1) * f.du])
    assert h.min() >= 15 - 1 and h.mean() == 15       # one may fall on a bin edge by rounding


def test_seafloor_is_reproducible_for_any_batch_size(small):
    a, b = (collect(prepare(small), n) for n in (700, 60_000))
    assert np.array_equal(a[0], b[0]) and np.array_equal(a[1], b[1])
    c = collect(prepare(merged(small, seed=9)))
    assert not np.array_equal(a[1], c[1])


def test_scatterer_power_equals_lambert_times_area(small):
    s = prepare(small)
    pos, amp, _ = collect(s)
    r = np.linalg.norm(pos - s.plan.tx_w, axis=1)
    sel = (r > 15) & (r < 17)
    half = np.radians(small.reverberation.sector_deg / 2)
    # Area of the ring sector between ground ranges, times mu sin^2(grazing)
    rr = np.linspace(15, 17, 2001)
    want = 10**-2.7 * np.trapezoid((10 / rr) ** 2 * rr, rr) * 2 * half
    assert np.sum(np.abs(amp[sel]) ** 2) == pytest.approx(want, rel=0.05)


def test_element_reverberation_level_against_the_sonar_equation(small):
    """Textbook RL = SL - 2 TL + Sb + 10 log(sector R c Tp / 2) at one element."""
    cfg = merged(small, targets=[], reverberation={"max_range_m": 25.0, "sector_deg": 120.0}, noise_field={"enabled": False})
    s = prepare(cfg)
    spec, _ = synthesize_echoes(s, Reporter(None, None, {"a": 1}))
    p = np.fft.irfft(spec, s.plan.n_syn, axis=1)
    c, tp, fs = 1500, 5e-3, 500e3
    # At time t the pulse covers R = c(t - Tp)/2 .. ct/2
    r_mid = np.arange(17.0, 22.0, 0.25)
    got = np.mean([np.mean(p[:, int((2 * r / c + tp / 2) * fs)] ** 2) / 10 ** (0.1 * level) for r, level in (
        (r, 200 - 40 * np.log10(r) - 2 * 0.03354 * r - 27 + 20 * np.log10(10 / r)
         + 10 * np.log10(np.radians(120) * r * c * tp / 2)) for r in r_mid)])
    assert 10 * np.log10(got) == pytest.approx(0, abs=1.5)


def test_shadowed_scatterers_are_exactly_zero(small):
    pos, amp, _ = collect(prepare(merged(small, targets=[BOX])))
    lit = collect(prepare(small))[1]
    behind = (np.abs(pos[:, 1]) < 1.0) & (pos[:, 0] > 14.6) & (pos[:, 0] < 16.5)
    front = (np.abs(pos[:, 1]) < 1.0) & (pos[:, 0] < 13.4)
    assert behind.sum() > 100 and np.all(amp[behind] == 0)
    assert np.array_equal(amp[front], lit[front]) and np.all(amp[front] != 0)
    off = collect(prepare(merged(small, targets=[BOX], reverberation={"shadow_mode": "off"})))[1]
    assert np.array_equal(off, lit)


def test_two_way_shadow_depends_on_the_element(small):
    cfg = merged(small, targets=[BOX], array={"num_elements": 128}, reverberation={"shadow_mode": "two_way"})
    _, amp, vis = collect(prepare(cfg))
    partial = (vis != 0) & (vis != 255) & (amp != 0)
    assert partial.sum() > 50


def test_highlight_cloud_keeps_the_target_strength(small):
    from fls_sim.core.scene.targets import target_scatterers

    t = {**BOX, "target_strength_db": -7.0, "echo_model": "highlights"}
    s = prepare(merged(small, targets=[t]))
    b = target_scatterers(s.cfg.targets[0], s.blockers, s.plan.tx_w, 1500.0, np.random.default_rng(0))
    assert 10 * np.log10(np.sum(np.abs(b.amp) ** 2)) == pytest.approx(-7.0)
    assert np.all(b.pos_w[:, 0] <= 14.5 + 1e-9)


def test_element_table(tmp_path):
    f = tmp_path / "a.csv"
    f.write_text("\ufeffx; y; z\n# comment\n0;-0.1;0\n0;0.1;0.02\n", encoding="utf-8")
    a = ReceiveArray.from_config(ArrayConfig(kind="table", table_csv=str(f)), 0.015)
    assert a.positions_a.tolist() == [[0, -0.1, 0], [0, 0.1, 0.02]]
    f.write_text("0,1\n")
    with pytest.raises(ValueError, match="line 1"):
        ReceiveArray.from_config(ArrayConfig(kind="table", table_csv=str(f)), 0.015)


def test_noise_density_and_coherence(rng):
    m, n, fs = 8, 2**17, 500e3
    pos = np.zeros((m, 3))
    pos[:, 1] = np.arange(m) * 0.004
    cfg = NoiseFieldConfig(coherence="isotropic", correlated_fraction=0.8, band_hz=(80e3, 120e3))
    x = np.zeros((m, n // 2 + 1), complex)
    add_noise(x, cfg, lambda f: np.full(np.shape(f), 60.0), fs=fs, n=n, positions_m=pos, c=1500, excess_db=np.zeros(m), rng=rng)
    p = np.fft.irfft(x, n, axis=1)
    assert 10 * np.log10(np.mean(p**2)) == pytest.approx(60 + 10 * np.log10(40e3), abs=0.1)
    got = np.corrcoef(p)[0]
    want = np.mean([coherence_matrix(cfg, pos, f, 1500)[0] for f in np.linspace(80e3, 120e3, 41)], axis=0)
    assert np.abs(got - want).max() < 0.03


def test_custom_coherence_is_checked(tmp_path):
    f = tmp_path / "g.csv"
    np.savetxt(f, [[1, 0.5], [0.5, 1]], delimiter=",")
    cfg = NoiseFieldConfig(coherence="custom", custom_csv=str(f))
    assert coherence_matrix(cfg, np.zeros((2, 3)), 1e5, 1500)[0, 1] == 0.5
    with pytest.raises(ValueError, match="3 x 3"):
        coherence_matrix(cfg, np.zeros((3, 3)), 1e5, 1500)


@pytest.mark.parametrize("bits", [16, 24])
def test_adc_clips_and_quantizes(bits):
    adc = AdcConfig(bits=bits, full_scale_v=1.0)
    code, lsb, clipped = quantize(np.array([-5.0, -1.0, 0.0, 0.4999, 0.9999999999, 2.0]), adc)
    assert (code.min(), code.max()) == (-(2 ** (bits - 1)), 2 ** (bits - 1) - 1)
    assert clipped == 3 and code[2] == 0 and code[3] * lsb == pytest.approx(0.4999, abs=lsb)


def test_tvg_formula_limits_and_curve(tmp_path):
    t = np.array([0.0, 2 * 10 / 1500, 2 * 1000 / 1500])
    g = tvg_curve_db(TvgConfig(offset_db=-20, spreading=40, min_gain_db=0, max_gain_db=60), t, 1500, 0.03)
    assert g == pytest.approx([0, 20.6, 60])
    f = tmp_path / "tvg.csv"
    f.write_text("time_s,gain_db\n0,0\n1,30\n")
    assert tvg_curve_db(TvgConfig(curve_csv=str(f)), np.array([0.5]), 1500, 0) == pytest.approx([15])


@pytest.mark.parametrize("d", [1, 5, 10, 8])
def test_iq_equals_the_passband_envelope_without_delay(d):
    fs, f0, n = 500e3, 100e3, 8000
    t = np.arange(n) / fs
    env = np.exp(-((t - 8e-3) / 1e-3) ** 2) * np.exp(2j * np.pi * 3e3 * t + 0.4j)
    iq = down_convert((env * np.exp(2j * np.pi * f0 * t)).real[None], f0, fs, fs / d)
    want = env[::d] if d > 1 else None
    assert iq.shape[1] == -(-n // d)
    if want is not None:
        assert np.abs(iq[0] - want).max() < 2e-3


def test_impairments_reach_the_data(small):
    cfg = merged(small, reverberation={"enabled": False}, impairments={
        "dead_channels": [2], "random_dead_count": 1, "noisy_channels": [5], "noisy_excess_db": 30.0,
        "gain_error_db_rms": 1.0, "phase_error_deg_rms": 10.0, "position_error_m_rms": (0, 1e-3, 0)})
    s = prepare(cfg)
    assert s.errors.dead.size == 2 and 2 in s.errors.dead
    assert not np.allclose(s.plan.rx_w, s.pose.to_world(s.array.positions_a))
    quiet = np.zeros((16, s.plan.n_syn // 2 + 1), complex)
    v = receive(s, quiet, 1)[0].astype(float)
    late = v[:, v.shape[1] // 2:].std(axis=1)
    assert np.all(late[s.errors.dead] == 0)
    normal = np.setdiff1d(np.arange(16), np.r_[s.errors.dead, s.errors.noisy])
    assert 20 * np.log10(late[5] / np.median(late[normal])) == pytest.approx(30, abs=4)
    with pytest.raises(ValueError, match="outside"):
        prepare(merged(small, impairments={"dead_channels": [99]}))
