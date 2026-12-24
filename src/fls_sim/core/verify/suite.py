"""Closed-loop verification: simulate a known scene, image it, compare with theory."""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, replace

import numpy as np
import psutil
import scipy.fft as sfft

from ..config.library import LIBRARY
from ..config.models import SimConfig
from ..engine import PingSetup, ground_truth, prepare, receive, simulate, synthesize_echoes, target_truth
from ..geometry.outline import points_inside
from ..kernels import ScattererBatch, make_kernel
from ..processing.beamformer import beamform
from ..processing.matched_filter import compress, pressure_spectrum
from ..progress import CancelToken, ProgressFn, Reporter
from ..receiver.frontend import quantize
from ..receiver.noise import coherence_matrix
from ..results import GroundTruth, PingResult, RunStats
from ..scene.targets import target_scatterers
from .metrics import TargetMeasurement, background_power, measure_target
from .report import Check, VerificationReport
from .theory import array_weights, spectral_window

GOLDEN_BEARINGS = (0.0, 30.0, -55.0)


@dataclass(frozen=True)
class SceneMeasurement:
    """Metrics of one target in any scene. ``snr_db`` counts noise and reverberation as background."""

    target: TargetMeasurement
    snr_db: float
    snr_theory_db: float

    @property
    def snr_delta_db(self) -> float:
        return self.snr_db - self.snr_theory_db


def golden_scene(cfg: SimConfig, *, output_snr_db: float = 32.0) -> SimConfig:
    """Golden reference scene for the array, pulse, water and receiver of ``cfg``.

    One point target ahead in white noise, without reverberation or impairments. The source level
    is set so that the predicted output SNR is ``output_snr_db``, where noise is easy to measure.
    """
    from ..config.presets import golden_reference

    base = golden_reference().model_dump()
    for part in ("array", "waveform", "environment", "compute"):
        base[part] = cfg.model_dump()[part]
    base["name"], base["seed"] = f"{cfg.name}_golden", cfg.seed
    base["platform"]["position_ned_m"] = (0.0, 0.0, min(10.0, cfg.environment.water_depth_m / 2))
    for key in ("bandpass_enabled", "bandpass_hz", "bandpass_order", "adc", "iq_enabled", "iq_sample_rate_hz"):
        base["receiver"][key] = cfg.model_dump()["receiver"][key]
    for key in ("array_shading", "taylor_sll_db", "range_window", "sector_deg"):
        base["imaging"][key] = cfg.model_dump()["imaging"][key]
    band = cfg.waveform.effective_bandwidth_hz
    f0 = cfg.waveform.center_frequency_hz
    base["noise_field"]["band_hz"] = (max(0.0, f0 - 1.5 * band - 0.1 * f0),
                                      min(cfg.waveform.sample_rate_hz / 2, f0 + 1.5 * band + 0.1 * f0))
    pulse_m = 1500.0 * cfg.waveform.duration_s / 2
    r = max(50.0, 4 * pulse_m)
    base["receiver"]["record_range_m"] = base["imaging"]["max_range_m"] = r + 1.4 * pulse_m + 5.0
    scene = _place(SimConfig.model_validate({**base, "targets": [
        {**base["targets"][0], "position_ned_m": (r, 0.0, base["platform"]["position_ned_m"][2])}]}), 0.0)
    snr = ground_truth(prepare(scene)).targets[0].output_snr_db
    level = min(max(base["transmitter"]["source_level_db"] + output_snr_db - snr, 0.0), 260.0)
    return _edit(scene, transmitter={"source_level_db": level})


def measure(ping: PingResult, cfg: SimConfig, *, source: str = "adc", sidelobes: bool = True,
            progress: ProgressFn | None = None, cancel: CancelToken | None = None) -> list[SceneMeasurement]:
    """Measure every visible target of a ping. Reports values only; nothing passes or fails."""
    report = Reporter(progress, cancel, {"measure": 1.0})
    setup = prepare(cfg)
    comp = compress(ping, cfg, source, report.check)
    out = []
    shown = [t for t in ping.truth.targets if t.in_record and not t.occluded]
    for i, t in enumerate(shown):
        report.update("measure", i / len(shown), f"measuring {t.id}")
        m = measure_target(setup, comp, t, sidelobes=sidelobes, check=report.check)
        bg = background_power(setup, comp, t, check=report.check)
        snr = m.peak_db + 10 * np.log10(2) - 10 * np.log10(bg) if bg > 0 else float("inf")
        out.append(SceneMeasurement(m, float(snr), t.output_snr_db))
    report.update("measure", 1.0, "done")
    return out


def _edit(cfg: SimConfig, **sections) -> SimConfig:
    """Copy with ``section={field: value}`` changes, validated again."""
    data = cfg.model_dump()
    for name, value in sections.items():
        if isinstance(value, dict):
            data[name] = {**data[name], **value}
        else:
            data[name] = value
    return SimConfig.model_validate(data)


def _quiet(cfg: SimConfig, **more) -> SimConfig:
    """Noise-free, reverberation-free copy with a 24-bit converter, for deterministic checks."""
    base = dict(noise_field={"enabled": False}, reverberation={"enabled": False})
    rx = {"adc": {"enabled": False}, **more.pop("receiver", {})}
    return _edit(cfg, **base, receiver=rx, **more)


def _place(cfg: SimConfig, bearing_deg: float, **target) -> SimConfig:
    """Move the first target to a new bearing at the same range in the array plane."""
    setup = prepare(cfg)
    t = cfg.targets[0]
    r = float(np.linalg.norm(np.asarray(t.position_ned_m) - setup.pose.origin_w))
    b = np.radians(bearing_deg)
    pos = setup.pose.to_world(np.array([r * np.cos(b), r * np.sin(b), 0.0]))
    return _edit(cfg, targets=[{**t.model_dump(), "position_ned_m": tuple(pos), "shape": "point",
                                "echo_model": "point", **target}])


def _ping(setup: PingSetup, echoes: np.ndarray, noise_seed: int | None, truth: GroundTruth, report: Reporter) -> PingResult:
    report.check()
    adc, lsb, clipped, tvg = receive(setup, echoes, noise_seed)
    return PingResult(adc, lsb, None, 0.0, setup.plan.fs, setup.cfg.receiver.iq_sample_rate_hz, tvg, truth,
                      RunStats(setup.backend, 0, 0, 0, clipped, 0))


def verify(cfg: SimConfig, *, trials: int = 50, physics: bool = True, scale: bool = False,
           progress: ProgressFn | None = None, cancel: CancelToken | None = None) -> VerificationReport:
    """Run the golden reference checks on ``cfg`` and, by default, the physics checks.

    ``cfg`` needs one unobstructed target. Impairments are switched off for every check, because
    the theory describes an ideal array. ``scale`` adds the full-size memory checks.
    """
    if not cfg.targets:
        raise ValueError("verification needs at least one target in the configuration")
    stages = {"golden": 3.0, "snr": 0.12 * trials + 1}
    if physics:
        stages["physics"] = 12.0
    if scale:
        stages["scale"] = 15.0
    report = Reporter(progress, cancel, stages)
    clean = {k: v for k, v in type(cfg.impairments)().model_dump().items()}
    cfg = _edit(cfg, impairments=clean, targets=[cfg.targets[0].model_dump()])
    out = VerificationReport(info={"scenario": cfg.name, "seed": cfg.seed, "trials": trials,
                                   "backend": prepare(cfg).backend})
    _golden(cfg, out, report)
    _snr(cfg, out, report, trials)
    if physics:
        for i, fn in enumerate(PHYSICS):
            report.update("physics", i / len(PHYSICS), fn.__name__.strip("_").replace("_", " "))
            fn(cfg, out, report)
    if scale:
        _scale(cfg, out, report)
    out.info["elapsed_s"] = round(report.elapsed, 1)
    report.update(list(stages)[-1], 1.0, "done")
    return out


# --------------------------------------------------------------------------- golden reference

def _golden(cfg: SimConfig, out: VerificationReport, report: Reporter) -> None:
    for i, bearing in enumerate(GOLDEN_BEARINGS):
        report.update("golden", i / len(GOLDEN_BEARINGS), f"golden target at {bearing:g} deg")
        case = _place(_quiet(cfg), bearing)
        setup = prepare(case)
        ping = simulate(case, setup=setup, cancel=report.cancel)
        truth = ping.truth.targets[0]
        tag = f"at {bearing:g} deg"
        if i == 0:
            y, offs, f_ref = pressure_spectrum(ping, case)
            ref = setup.plan.pulse.spectrum(f_ref + offs, truth.doppler_factor)
            mid = setup.array.num_elements // 2
            level = 10 * np.log10(np.sum(np.abs(y[mid]) ** 2) / np.sum(np.abs(ref) ** 2) / 2)
            out.checks.append(Check("golden", "Echo level at one element", float(level), truth.echo_level_db, 0.1,
                                    "dB re 1 uPa"))
        m = measure_target(setup, compress(ping, case, check=report.check), truth, check=report.check)
        bw = np.degrees(0.886 * setup.sine_cell / np.cos(np.radians(truth.image_cone_deg)))
        out.checks += [
            Check("golden", f"Range error {tag}", 1e3 * m.range_error_m, 0.0, 250 * setup.range_cell_m, "mm"),
            Check("golden", f"Bearing error {tag}", m.bearing_error_deg, 0.0, round(0.1 * float(bw), 4), "deg"),
            Check("golden", f"Bearing PSLR {tag}", m.bearing_pslr_db, m.bearing_pslr_theory_db, 0.5, "dB")]
        if case.waveform.kind != "cw":     # the CW response is a triangle without range sidelobes
            out.checks.append(Check("golden", f"Range PSLR {tag}", m.range_pslr_db, m.range_pslr_theory_db, 0.5, "dB"))


def _snr(cfg: SimConfig, out: VerificationReport, report: Reporter, trials: int) -> None:
    """Average output SNR over independent noise draws through the full receiver and ADC."""
    case = _edit(cfg, noise_field={"enabled": True}, reverberation={"enabled": False})
    setup = prepare(case)
    truth = ground_truth(setup)
    echoes, _ = synthesize_echoes(setup, report, include=("target",))
    peak, noise = [], []
    for i in range(trials):
        report.update("snr", i / trials, f"noise draw {i + 1} of {trials}")
        comp = compress(_ping(setup, echoes, cfg.seed + 1000 + i, truth, report), case)
        t = truth.targets[0]
        peak.append(10 ** (measure_target(setup, comp, t, sidelobes=False, check=report.check).peak_db / 10) * 2)
        noise.append(background_power(setup, comp, t, check=report.check))
    each = 10 * np.log10(np.array(peak) / np.array(noise))
    mean = float(10 * np.log10(np.mean(peak) / np.mean(noise)))
    out.checks.append(Check("golden", "Output SNR", mean, truth.targets[0].output_snr_db, 0.5, "dB",
                            note=f"{trials} draws, one draw scatters by {np.std(each):.2f} dB"))
    out.info["snr_per_draw_db"] = [round(float(x), 3) for x in each]


# --------------------------------------------------------------------------- physics checks

def _kernel_agreement(cfg: SimConfig, out: VerificationReport, report: Reporter) -> None:
    """Same random scatterers through both kernels, platform moving at 2 m/s."""
    case = _quiet(cfg, platform={"velocity_ned_mps": (2.0, 0.5, 0.0)}, waveform={"taper": 0.1})
    setup = prepare(case)
    plan, rng = setup.plan, np.random.default_rng(5)
    r = rng.uniform(0.2, 0.9, 60) * case.receiver.record_range_m
    b = rng.uniform(-np.pi / 3, np.pi / 3, r.size)
    pos = setup.pose.to_world(np.stack([r * np.cos(b), r * np.sin(b), np.zeros_like(r)], 1))
    amp = (rng.normal(size=r.size) + 1j * rng.normal(size=r.size)) * r**2 / r.mean() ** 2
    batch = ScattererBatch(pos, np.zeros_like(pos), amp)
    v = 2 * np.linalg.norm(plan.vel_platform) / plan.c
    pick = np.linspace(0, plan.num_elements - 1, 8).astype(int)
    plan = replace(plan, rx_w=plan.rx_w[pick], eta_bounds=(1 - v * 1.01, 1 + v * 1.01))
    spec = []
    for method in ("direct", "spectral"):
        k = make_kernel(method, setup.backend, plan.device)
        k.begin(plan)
        k.add(batch)
        spec.append(k.finish())
    ref, fast = spec
    f = (fast.first_bin + np.arange(fast.data.shape[1])) / plan.duration
    band = np.abs(f - plan.pulse.f0) <= plan.pulse.effective_bandwidth / 2
    a = ref.data[:, fast.first_bin:fast.first_bin + f.size][:, band]
    err = np.linalg.norm(fast.data[:, band] - a) / np.linalg.norm(a)
    out.checks.append(Check("physics", "Direct against spectral kernel", float(err), 0, 1e-3, "relative", "at_most"))


def _moving_target(cfg: SimConfig, out: VerificationReport, report: Reporter) -> None:
    """Uncorrected range shift of a closing target against the ambiguity function."""
    if cfg.waveform.kind == "cw":
        return
    base = _place(_quiet(cfg), 0.0)
    setup = prepare(base)
    look = setup.pose.rot_wa[:, 0]
    case = _place(base, 0.0, velocity_ned_mps=tuple(float(x) for x in -2.0 * look))
    setup = prepare(case)
    ping = simulate(case, setup=setup, cancel=report.cancel)
    t = ping.truth.targets[0]
    m = measure_target(setup, compress(ping, case), t, sidelobes=False)
    out.checks.append(Check("physics", "Doppler range shift at 2 m/s closing", 1e3 * m.range_error_raw_m,
                            1e3 * t.doppler_range_shift_m, 2.0, "mm"))


def _floor_case(cfg: SimConfig, **rev) -> SimConfig:
    alt = 10.0
    depth = max(cfg.platform.position_ned_m[2], 1.0)
    r_max = 52.0
    return _edit(cfg, targets=[], noise_field={"enabled": False},
                 array={"pattern": {"kind": "omni"}},
                 platform={"position_ned_m": (0.0, 0.0, depth), "velocity_ned_mps": (0.0, 0.0, 0.0), "roll_deg": 0.0,
                           "pitch_deg": 0.0},
                 environment={"water_depth_m": depth + alt},
                 receiver={"record_range_m": r_max, "adc": {"enabled": False}},
                 reverberation={"enabled": True, "min_range_m": 25.0, "max_range_m": r_max, **rev})


def _floor_cells(setup: PingSetup) -> tuple[np.ndarray, np.ndarray]:
    r = np.arange(32.0, 46.0, setup.range_cell_m)
    # A linear array measures the cone angle; stay inside the transmit sector.
    return r, np.arange(-0.70, 0.70, setup.sine_cell)


def _psf_power(setup: PingSetup) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """|point response|^2 against range offset and against sine offset."""
    pulse, im = setup.plan.pulse, setup.cfg.imaging
    f = np.linspace(pulse.f0 - 0.65 * pulse.bandwidth, pulse.f0 + 0.65 * pulse.bandwidth, 1201)
    p = np.abs(pulse.spectrum(f)) ** 2 * spectral_window(im, pulse, f)
    dr = np.arange(-12 * 8, 12 * 8 + 1) * setup.range_cell_m / 8
    hr = np.abs(np.exp(4j * np.pi / setup.medium.c * np.outer(dr, f - pulse.f0)) @ p / p.sum()) ** 2
    w, y = array_weights(im, setup.array.positions_a), setup.array.positions_a[:, 1]
    du = np.arange(-40 * 8, 40 * 8 + 1) * setup.sine_cell / 8
    hu = np.abs(np.exp(2j * np.pi / setup.plan.wavelength * np.outer(du, y)) @ w) ** 2
    return dr, hr, du, hu


def _seafloor_statistics(cfg: SimConfig, out: VerificationReport, report: Reporter) -> None:
    """Speckle and mean level of the beamformed seafloor."""
    if cfg.waveform.kind == "cw" or cfg.array.kind != "ula":
        return
    for label, rev in (("Rayleigh", {"statistics": "rayleigh"}), ("K, shape 2", {"statistics": "k", "k_shape": 2.0})):
        case = _floor_case(cfg, **rev)
        setup = prepare(case)
        ping = simulate(case, setup=setup, cancel=report.cancel)
        comp = compress(ping, case)
        r, u = _floor_cells(setup)
        z, rate = comp.full()
        img = beamform(z, rate, 0.0, setup.array.positions_a, setup.tx_a, array_weights(case.imaging,
                       setup.array.positions_a), r, u, setup.medium.c, comp.f_ref, comp.half_pulse,
                       backend=setup.backend, check=report.check)
        floor, plan = setup.seafloor, setup.plan
        # Cone angle to azimuth on the seafloor.
        cosg = np.sqrt(1 - (floor.altitude / r[:, None]) ** 2)
        s_az = u[None] / cosg
        dr, hr, du, hu = _psf_power(setup)
        area = r[:, None] * np.trapezoid(hr, dr) * np.trapezoid(hu, du) / (cosg * np.sqrt(1 - s_az**2))
        dirs = floor.positions(np.repeat(r, u.size), s_az.ravel()) - plan.tx_w
        tx = plan.transmit_gain(dirs / np.linalg.norm(dirs, axis=1, keepdims=True)).reshape(s_az.shape)
        power = (plan.source_peak * tx / r[:, None] ** 2 * 10 ** (-plan.alpha0 * r[:, None] / 10)) ** 2 * \
            floor.mean_power(r[:, None], s_az, area)
        x = np.abs(img) ** 2 / power
        if floor._texture is None:
            want = 2.0
            out.checks.append(Check("physics", "Seafloor mean level against Lambert", float(10 * np.log10(x.mean())),
                                    0.0, 1.0, "dB"))
        else:
            # Smear the drawn texture with the point response to get each cell's mean power.
            cfg_r = case.reverberation
            mean = np.zeros_like(x)
            for w1, d1 in zip(hr[::2], dr[::2]):
                report.check()
                ir = np.clip(((r + d1 - floor.r0) / cfg_r.k_patch_range_m).astype(int), 0, floor._texture.shape[0] - 1)
                row = np.zeros_like(x)
                for w2, d2 in zip(hu[::4], du[::4]):
                    s2 = (u + d2)[None] / cosg
                    iu = np.clip(((s2 - floor.u0) / cfg_r.k_patch_sin).astype(int), 0, floor._texture.shape[1] - 1)
                    row += w2 * floor._texture[ir[:, None], iu]
                mean += w1 * row
            want = 2 * np.mean(mean**2) / np.mean(mean) ** 2
        got = np.mean(x**2) / np.mean(x) ** 2
        out.checks.append(Check("physics", f"Speckle second moment, {label}", float(got), float(want),
                                0.05 * float(want), "", note=f"{x.size:,} cells"))
        if floor._texture is None:
            _reverb_coherence(setup, ping, out, report)


def _reverb_coherence(setup: PingSetup, ping: PingResult, out: VerificationReport, report: Reporter) -> None:
    """Coherence between elements against the value implied by the scatterer geometry."""
    y, offs, f_ref = pressure_spectrum(ping, setup.cfg)
    k = np.rint(offs / (offs[1] - offs[0])).astype(int)
    n = sfft.next_fast_len(2 * k.size)
    buf = np.zeros((y.shape[0], n), complex)
    buf[:, k % n] = y
    z = sfft.ifft(buf, axis=1)
    t = np.arange(n) / (n * (offs[1] - offs[0]))
    c, plan, floor = setup.medium.c, setup.plan, setup.seafloor
    z = z[:, (t > 2 * 32 / c + plan.pulse.duration) & (t < 2 * 46 / c)]
    r = np.repeat(np.linspace(32, 46, 29), 240)
    u = np.tile(np.linspace(-0.999, 0.999, 240) * -floor.u0, 29)
    pos = floor.positions(r, u)
    d = pos - plan.tx_w
    g = plan.transmit_gain(d / np.linalg.norm(d, axis=1, keepdims=True))
    p = floor.mean_power(r, u, r / np.sqrt(1 - u * u)) * g**2 / r**4 * 10 ** (-plan.alpha0 * r / 5)
    # At each instant a range ring sounds at one frequency of the sweep, so near rings, which are
    # the loudest, weight the coherence toward the frequency they have at that time.
    x = 2 * (np.linspace(32 + c * plan.pulse.duration / 2, 46, 24)[:, None] - r[None]) / c
    live = (x >= 0) & (x <= plan.pulse.duration)
    f = np.where(live, plan.pulse.frequency(np.clip(x, 0, plan.pulse.duration)), 0.0)
    q = live * plan.pulse.envelope(x) ** 2 * p
    m = setup.array.num_elements
    worst, at = 0.0, 0
    for lag in (1, 2, 3, 5, 8, 12, 20):
        if lag >= m // 2:
            break
        i = np.arange(0, m - lag)
        a, b = z[i], z[i + lag]
        got = np.sum(a * np.conj(b)) / np.sqrt(np.sum(np.abs(a) ** 2) * np.sum(np.abs(b) ** 2))
        some = i[:: max(1, i.size // 12)]
        want = 0
        for j in some:
            report.check()
            tau = (np.linalg.norm(pos - plan.rx_w[j], axis=1) - np.linalg.norm(pos - plan.rx_w[j + lag], axis=1)) / c
            want += np.sum(q * np.exp(-2j * np.pi * f * tau)) / q.sum() / some.size
        if abs(got - want) >= worst:
            worst, at = float(abs(got - want)), lag
    out.checks.append(Check("physics", "Reverberation coherence, largest deviation", worst, 0, 0.05, "", "at_most",
                            f"at a spacing of {at} elements"))


def _shadow(cfg: SimConfig, out: VerificationReport, report: Reporter) -> None:
    """Image power in the shadow core with and without the target body."""
    if cfg.waveform.kind == "cw":
        return
    base = _edit(_floor_case(cfg), imaging={"array_shading": "taylor", "range_window": "hann"})
    depth = base.environment.water_depth_m
    setup = prepare(base)
    az = setup.pose.look_azimuth_rad
    o = setup.pose.origin_w
    g = 34.0
    box = dict(id="wall", position_ned_m=(o[0] + g * np.cos(az), o[1] + g * np.sin(az), depth - 1.0),
               target_strength_db=-100.0, shape="box", dimensions_m=(1.0, 6.0, 2.0), heading_deg=float(np.degrees(az)))
    with_box = _edit(base, targets=[box])
    levels = []
    for case in (base, with_box):
        s = prepare(case)
        ping = simulate(case, setup=s, cancel=report.cancel)
        comp = compress(ping, case)
        z, rate = comp.full()
        r, u = np.arange(37.0, 41.5, s.range_cell_m), np.linspace(-0.05, 0.05, 9)
        # Every sample must be shadowed, checked with the ray test itself.
        if s.blockers:
            sines = np.repeat(u[None], r.size, 0) / np.sqrt(1 - (s.seafloor.altitude / r[:, None]) ** 2)
            pts = s.seafloor.positions(np.repeat(r, u.size), sines.ravel())
            assert s.blockers[0].blocks(s.plan.tx_w, pts).all()
        img = beamform(z, rate, 0.0, s.array.positions_a, s.tx_a, array_weights(case.imaging, s.array.positions_a), r,
                       u, s.medium.c, comp.f_ref, comp.half_pulse, backend=s.backend, check=report.check)
        levels.append(10 * np.log10(np.mean(np.abs(img) ** 2)))
    out.checks.append(Check("physics", "Shadow depth", float(levels[0] - levels[1]), 0, 20.0, "dB", "at_least"))


def _noise_field(cfg: SimConfig, out: VerificationReport, report: Reporter) -> None:
    """Noise density and coherence measured through the receiver.

    The converter is off here: at low TVG the noise can sit below one LSB, which is a real effect
    but not the one under test.
    """
    case = _edit(cfg, targets=[], reverberation={"enabled": False}, receiver={"adc": {"enabled": False}},
                 noise_field={"enabled": True, "coherence": "isotropic", "correlated_fraction": 1.0})
    setup = prepare(case)
    plan = setup.plan
    truth = GroundTruth([], plan.c, 0, 0, 0, 0, 0, 0, [], [])
    silent = np.zeros((plan.num_elements, plan.n_syn // 2 + 1), complex)
    power, cross, count = 0.0, None, 0
    lags = [q for q in (1, 2, 3, 4, 6) if q < plan.num_elements]
    for i in range(4):
        ping = _ping(setup, silent, cfg.seed + 500 + i, truth, report)
        y, offs, f_ref = pressure_spectrum(ping, case)
        keep = np.abs(offs) <= 5e3
        y = y[:, keep]
        # |Y|^2 / T is the density of the envelope, twice the one-sided pressure density.
        power += np.mean(np.abs(y) ** 2) / (setup.num_samples / plan.fs) / 2
        rho = np.array([np.sum(y[:-q] * np.conj(y[q:])).real / np.sum(np.abs(y) ** 2) * y.shape[0] / (y.shape[0] - q)
                        for q in lags])
        cross = rho if cross is None else cross + rho
        count += 1
    want_db = float(setup.noise_density(plan.pulse.f0))
    out.checks.append(Check("physics", "Noise density", float(10 * np.log10(power / count)), want_db, 0.5,
                            "dB re 1 uPa^2/Hz"))
    want = np.mean([[coherence_matrix(case.noise_field, setup.array.positions_a, fi, plan.c)[0, q] for q in lags]
                    for fi in f_ref + np.linspace(-5e3, 5e3, 21)], axis=0)
    dev = np.abs(cross / count - want)
    out.checks.append(Check("physics", "Noise coherence, largest deviation", float(dev.max()), 0, 0.05, "", "at_most"))


def _adc(cfg: SimConfig, out: VerificationReport, report: Reporter) -> None:
    """Quantization SNR of a full-scale sine."""
    adc = cfg.receiver.adc.model_copy(update={"enabled": True})
    n = 200_000
    x = adc.full_scale_v * (1 - 2.0 ** (1 - adc.bits)) * np.sin(2 * np.pi * 0.1234567 * np.arange(n) + 0.3)
    code, lsb, _ = quantize(x, adc)
    snr = 10 * np.log10(np.mean(x**2) / np.mean((code * lsb - x) ** 2))
    out.checks.append(Check("physics", f"ADC SNR at {adc.bits} bits", float(snr), 6.02 * adc.bits + 1.76, 1.0, "dB"))


def _model_targets(cfg: SimConfig, out: VerificationReport, report: Reporter) -> None:
    """Echo power of the built-in models at several aspects, and drawn against simulated shadows."""
    base = _floor_case(cfg)
    depth = base.environment.water_depth_m
    setup = prepare(base)
    az, o = setup.pose.look_azimuth_rad, setup.pose.origin_w

    def model(shape: str, heading: float, size: float) -> dict:
        l, w, h = (size / LIBRARY[shape].dimensions_m[0] * q for q in LIBRARY[shape].dimensions_m)
        return dict(id=shape, shape=shape, position_ned_m=(o[0] + 30 * np.cos(az), o[1] + 30 * np.sin(az), depth - 0.6 * h),
                    heading_deg=float(np.degrees(az)) % 360 + heading, dimensions_m=(l, w, h))

    error, wrong = 0.0, 0.0
    for shape in LIBRARY:
        for heading in (0.0, 50.0, 90.0, -135.0):
            report.check()
            t = _edit(base, targets=[model(shape, heading, 6.0)]).targets[0]
            amp = target_scatterers(t, [], setup.plan.tx_w, setup.plan.c, np.random.default_rng(cfg.seed)).amp
            error = max(error, abs(10 * np.log10(np.sum(np.abs(amp) ** 2)) - t.target_strength_db))
        # The scatterers that the simulation silences against the outline in the ground truth.
        s = prepare(_edit(base, targets=[model(shape, 50.0, 6.0)]))
        loops = target_truth(s, 0).shadow_loops
        hidden = drawn = np.zeros(0, bool)
        for batch, _ in s.seafloor.batches(200_000):
            report.check()
            inside = np.zeros(len(batch), bool)
            for q in loops:
                inside ^= points_inside(batch.pos_w[:, 0], batch.pos_w[:, 1], q)
            hidden, drawn = np.append(hidden, batch.amp == 0), np.append(drawn, inside)
        wrong = max(wrong, float(np.mean(hidden != drawn) / max(np.mean(hidden), 1e-12)))
    out.checks.append(Check("physics", "Target strength of built-in models, largest error", error, 0, 1e-6, "dB", "at_most"))
    out.checks.append(Check("physics", "Drawn against simulated shadow, area that differs", 100 * wrong, 0, 3.0, "%", "at_most"))


PHYSICS = (_kernel_agreement, _moving_target, _seafloor_statistics, _shadow, _model_targets, _noise_field, _adc)


# --------------------------------------------------------------------------- full-size checks

class PeakMemory:
    """Samples resident memory every 10 ms while a block runs."""

    def __enter__(self) -> "PeakMemory":
        self._proc, self._stop = psutil.Process(), threading.Event()
        self.start_mb = self.peak_mb = self._proc.memory_info().rss / 1e6
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()
        return self

    def _run(self) -> None:
        while not self._stop.wait(0.01):
            self.peak_mb = max(self.peak_mb, self._proc.memory_info().rss / 1e6)

    def __exit__(self, *exc) -> None:
        self._stop.set()
        self._thread.join()

    @property
    def added_mb(self) -> float:
        return self.peak_mb - self.start_mb


def _scale(cfg: SimConfig, out: VerificationReport, report: Reporter) -> None:
    """Memory of the kernel at 128 x 10,000 and of a complete ping over the whole seafloor."""
    full = SimConfig(compute=cfg.compute.model_dump())
    setup = prepare(full)
    cap = full.compute.memory_cap_mb
    batch = next(iter(setup.seafloor.batches(10_000)))[0]
    while len(batch) < 10_000:
        batch = ScattererBatch(*(np.concatenate([getattr(batch, f)] * 2) for f in ("pos_w", "vel_w", "amp")), "seafloor")
    batch = ScattererBatch(batch.pos_w[:10_000], batch.vel_w[:10_000], batch.amp[:10_000], "seafloor")
    report.update("scale", 0.0, "10,000 scatterers")
    with PeakMemory() as mem:
        k = make_kernel("spectral", setup.backend, full.compute.device)
        k.begin(setup.plan)
        k.add(batch)
        k.finish()
    dense = 128 * 10_000 * setup.num_samples * 8 / 1e9
    out.checks.append(Check("scale", "Memory for 128 x 10,000", mem.added_mb, 0, cap, "MB", "at_most",
                            f"a dense tensor would need {dense:.0f} GB"))
    report.update("scale", 0.05, f"full seafloor, {setup.seafloor.num_scatterers:,} scatterers")
    t = time.perf_counter()
    with PeakMemory() as mem:
        simulate(full, setup=setup, cancel=report.cancel)
    out.checks.append(Check("scale", "Memory for the full seafloor", mem.added_mb, 0, cap, "MB", "at_most",
                            f"{setup.seafloor.num_scatterers:,} scatterers in {time.perf_counter() - t:.0f} s"))


__all__ = ["SceneMeasurement", "VerificationReport", "golden_scene", "measure", "verify"]
