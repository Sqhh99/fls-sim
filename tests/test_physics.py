import numpy as np
import pytest

from fls_sim.core.config.models import EnvironmentConfig, WaveformConfig
from fls_sim.core.geometry.frames import rotation_rpy
from fls_sim.core.geometry.occlusion import Blocker, shadow_outline
from fls_sim.core.geometry.paths import solve_paths
from fls_sim.core.physics.absorption import Medium, francois_garrison, mackenzie_sound_speed, thorp
from fls_sim.core.physics.sonar_equation import echo_level
from fls_sim.core.waveform import Pulse


def ainslie_mccolm(f_khz, t, s, ph, z_km):
    """Independent simplified formula (1998), stated to agree with Francois-Garrison within about 10%."""
    f1, f2 = 0.78 * np.sqrt(s / 35) * np.exp(t / 26), 42 * np.exp(t / 17)
    return (0.106 * f1 * f_khz**2 / (f1**2 + f_khz**2) * np.exp((ph - 8) / 0.56)
            + 0.52 * (1 + t / 43) * (s / 35) * f2 * f_khz**2 / (f2**2 + f_khz**2) * np.exp(-z_km / 6)
            + 0.00049 * f_khz**2 * np.exp(-(t / 27 + z_km / 17)))


@pytest.mark.parametrize("t", [2, 10, 18])
def test_absorption_against_an_independent_formula(t):
    f = np.array([10, 30, 100, 300, 700.0])
    ours = francois_garrison(f * 1e3, t, 35, 8.0, 20) * 1e3
    assert np.allclose(ours, ainslie_mccolm(f, t, 35, 8.0, 0.02), rtol=0.12)


def test_thorp_and_sound_speed_reference_values():
    assert mackenzie_sound_speed(25, 35, 1000) == pytest.approx(1550.744, abs=1e-3)    # published check value
    assert thorp(1e3) * 1e3 == pytest.approx(0.066, abs=0.01)
    assert Medium(EnvironmentConfig(absorption_model="none"), 5).absorption(1e5) == 0


def test_echo_level_by_hand():
    # SL 210, R 50 m: 2 x 33.98 dB spreading, 2 x 1.677 dB absorption, TS -10
    assert echo_level(210, 50, 50, 0.03354, -10) == pytest.approx(210 - 2 * 33.979 - 2 * 1.677 - 10, abs=2e-3)


def test_rotation_order_and_signs():
    assert rotation_rpy(0, 0, 90) @ [1, 0, 0] == pytest.approx([0, 1, 0])      # heading east
    assert rotation_rpy(0, 90, 0) @ [1, 0, 0] == pytest.approx([0, 0, -1])     # bow up is negative down
    assert rotation_rpy(90, 0, 0) @ [0, 1, 0] == pytest.approx([0, 0, 1])      # starboard down
    r = rotation_rpy(10, 20, 30)
    assert r @ r.T == pytest.approx(np.eye(3))


def test_paths_satisfy_the_moving_geometry_exactly(rng):
    c, vp = 1500.0, np.array([4.0, -2.0, 0.5])
    x, vk, rx = rng.uniform(-60, 60, (20, 3)), rng.normal(0, 3, (20, 3)), rng.uniform(-1, 1, (5, 3))
    tx = np.array([0.1, 0, 0])
    p = solve_paths(x, vk, tx, rx, vp, c)
    xb = x + vk * p.t_bounce[:, None]
    assert np.linalg.norm(xb - tx, axis=1) == pytest.approx(c * p.t_bounce, rel=1e-12)
    for m in range(5):
        at_rx = rx[m] + vp * p.tau[m][:, None]
        assert np.linalg.norm(at_rx - xb, axis=1) == pytest.approx(c * (p.tau[m] - p.t_bounce), rel=1e-12)


def test_doppler_factor_is_the_derivative_of_arrival_time(rng):
    c, vp = 1500.0, np.array([5.0, 1.0, 0.0])
    x, vk, rx = rng.uniform(20, 60, (10, 3)), rng.normal(0, 4, (10, 3)), rng.uniform(-1, 1, (3, 3))
    tx, dt = np.zeros(3), 1e-4
    a = solve_paths(x, vk, tx, rx, vp, c, "exact")
    late, early = (solve_paths(x + vk * q, vk, tx + vp * q, rx + vp * q, vp, c).tau + q for q in (dt, -dt))
    assert a.eta == pytest.approx(2 * dt / (late - early), abs=1e-9)
    first = solve_paths(x, vk, tx, rx, vp, c)
    assert np.abs(first.eta - a.eta).max() < 6 * (12 / c) ** 2


def test_monostatic_doppler_matches_the_specification():
    p = solve_paths([[50.0, 0, 0]], [0, 0, 0], np.zeros(3), np.zeros((1, 3)), [3.0, 0, 0], 1500.0)
    assert p.eta[0, 0] == pytest.approx(1 + 2 * 3 / 1500, abs=1e-12)
    e = solve_paths([[50.0, 0, 0]], [0, 0, 0], np.zeros(3), np.zeros((1, 3)), [3.0, 0, 0], 1500.0, "exact")
    assert e.eta[0, 0] == pytest.approx(1503 / 1497, abs=1e-12)


@pytest.mark.parametrize("kind,axis", [("sphere", None), ("box", None), ("cylinder", "horizontal"), ("cylinder", "vertical")])
def test_ray_test_against_brute_force(kind, axis, rng):
    from fls_sim.core.config.models import TargetConfig

    t = TargetConfig(id="a", shape=kind, position_ned_m=(10, 1, 3), dimensions_m=(2.0, 1.0, 1.5), heading_deg=35,
                     cylinder_axis=axis or "horizontal")
    b = Blocker.from_target(t)
    o = np.zeros(3)
    pts = np.array([10, 1, 3]) * rng.uniform(0.6, 2.2, (1500, 1)) + rng.normal(0, 0.9, (1500, 3))
    s = np.linspace(0, 1, 6001)[:, None, None]
    loc = (o + s * (pts - o) - b.center_w) @ b.rot_wl
    if kind == "sphere":
        inside = np.linalg.norm(loc, axis=-1) < 1.0
    elif kind == "box":
        inside = np.all(np.abs(loc) < b.half, axis=-1)
    else:
        inside = (np.abs(loc[..., 0]) < 1.0) & (np.hypot(loc[..., 1], loc[..., 2]) < 0.5)
    brute = inside[:-1].any(axis=0)
    ours = b.blocks(o, pts)
    assert brute.sum() > 50 and (~brute).sum() > 50
    assert np.mean(ours != brute) < 0.004        # only grazing rays, limited by the brute-force step


def test_shadow_length_on_a_flat_seafloor():
    from fls_sim.core.config.models import TargetConfig

    b = Blocker.from_target(TargetConfig(id="a", shape="box", position_ned_m=(50, 0, 19.5), dimensions_m=(0.02, 2, 1)))
    poly = shadow_outline(b, np.array([0, 0, 10.0]), 20.0, 100.0, rays=3)
    assert poly[:, 0].max() - 50 == pytest.approx(1 * 50 / (10 - 1), abs=0.05)      # h R / (H - h)


@pytest.mark.parametrize("kind", ["lfm", "hfm", "cw"])
@pytest.mark.parametrize("sweep", ["up", "down"])
def test_pulse_spectrum_against_numerical_integration(kind, sweep):
    p = Pulse.from_config(WaveformConfig(kind=kind, sweep=sweep, taper=0.2))
    eta, dt = 1.003, 1 / 20e6
    t = (np.arange(int(p.duration / eta / dt) + 1) + 0.5) * dt
    s, f = p.analytic(eta * t), np.array([92e3, 100e3, 104.5e3])
    want = np.exp(-2j * np.pi * np.outer(f, t - p.duration / 2 / eta)) @ s * dt
    assert np.abs(p.spectrum(f, eta) - want).max() < 1e-9 * p.duration * 100
    x = np.linspace(1e-6, p.duration - 1e-6, 1001)
    assert np.gradient(p.phase(x), x)[5:-5] / 2 / np.pi == pytest.approx(p.frequency(x)[5:-5], rel=1e-4)
