"""The signal chain: scene, water, array, noise, receiver."""

from __future__ import annotations

import math
import time
from dataclasses import dataclass, replace
from functools import cached_property

import numpy as np
import scipy.fft as sfft
from scipy.signal import sosfilt

from .config.models import SimConfig
from .geometry.array import ReceiveArray, element_gain, transmit_gain
from .geometry.frames import ArrayPose, bearing_elevation_cone
from .geometry.occlusion import Blocker, shadow_loops
from .geometry.paths import solve_paths
from .kernels import PingPlan, cpu_backend, make_kernel, resolve_backend
from .physics.absorption import Medium
from .physics.noise_level import noise_density
from .physics.sonar_equation import amp_to_db, source_peak_upa
from .progress import CancelToken, Check, ProgressFn, Reporter, never
from .receiver.frontend import bandpass_sos, down_convert, quantize, tvg_curve_db, volts_per_upa
from .receiver.impairments import ElementErrors, draw_errors
from .receiver.noise import add_noise
from .results import GroundTruth, PingResult, RunStats, TargetTruth
from .scene.seafloor import Seafloor
from .scene.targets import make_blockers, target_scatterers
from .verify.theory import output_snr_db
from .waveform import Pulse

_ROWS = 16              # elements that pass the receiver at once
STAGES = {"targets": 1.0, "seafloor": 20.0, "noise": 2.0, "receiver": 3.0, "truth": 1.0}


@dataclass(frozen=True)
class PingSetup:
    """Everything derived from a configuration before any echo is computed."""

    cfg: SimConfig
    medium: Medium
    pose: ArrayPose
    array: ReceiveArray          # nominal geometry, the one a beamformer knows
    errors: ElementErrors
    plan: PingPlan               # true geometry, the one the echoes see
    num_samples: int
    backend: str
    backend_note: str

    @property
    def tx_a(self) -> np.ndarray:
        return np.asarray(self.cfg.transmitter.offset_array_m, float)

    def noise_density(self, f_hz):
        e = self.cfg.environment
        return noise_density(f_hz, e.wind_speed_mps, e.self_noise_db)

    @cached_property
    def blockers(self) -> list[Blocker]:
        return make_blockers(self.cfg.targets, self.plan.tx_w, self.medium.c)

    @property
    def range_cell_m(self) -> float:
        return self.medium.c / (2 * self.plan.pulse.effective_bandwidth)

    @property
    def sine_cell(self) -> float:
        """Bearing resolution cell in sine space, lambda / (M d)."""
        length = self.array.aperture_m + self.array.mean_spacing_m
        return min(2.0, self.plan.wavelength / length) if length > 0 else 2.0

    @cached_property
    def seafloor(self) -> Seafloor | None:
        cfg = self.cfg
        if not cfg.reverberation.enabled:
            return None
        return Seafloor(cfg.reverberation, seed=cfg.seed, c=self.medium.c, range_cell_m=self.range_cell_m,
                        sine_cell=self.sine_cell, record_range_m=cfg.receiver.record_range_m,
                        pulse_m=self.medium.c * self.plan.pulse.duration / 2, tx_w=self.plan.tx_w, look_azimuth_rad=self.pose.look_azimuth_rad,
                        seafloor_z=cfg.environment.water_depth_m, blockers=self.blockers, rx_w=self.plan.rx_w,
                        subarray=self.plan.subarray)


def prepare(cfg: SimConfig) -> PingSetup:
    """Resolve geometry, medium and grids."""
    pulse = Pulse.from_config(cfg.waveform)
    pose = ArrayPose.from_config(cfg.platform, cfg.array)
    medium = Medium(cfg.environment, max(float(pose.origin_w[2]), 0.0))
    array = ReceiveArray.from_config(cfg.array, medium.c / pulse.f0)
    errors = draw_errors(cfg.impairments, array.num_elements, cfg.seed)
    fs, c = cfg.waveform.sample_rate_hz, medium.c

    # Whole IQ samples in the record; the guard lets every recorded echo end inside the window.
    decim = int(round(fs / cfg.receiver.iq_sample_rate_hz)) if cfg.receiver.iq_enabled else 1
    n = math.ceil((2 * cfg.receiver.record_range_m / c + pulse.duration) * fs / decim) * decim
    extent = float(np.linalg.norm(array.positions_a, axis=1).max() + np.linalg.norm(cfg.transmitter.offset_array_m))
    speed = float(np.linalg.norm(pose.velocity_w))
    guard = 4 * pulse.duration + 2 * (extent + speed * n / fs) / c
    n_syn = sfft.next_fast_len(n + int(math.ceil(guard * fs)), real=True)
    n_syn += n_syn % 2

    backend, note = resolve_backend(cfg.compute)
    plan = PingPlan(
        pulse=pulse, fs=fs, n_syn=n_syn, c=c, absorption=medium.absorption,
        source_peak=source_peak_upa(cfg.transmitter.source_level_db),
        transmit_gain=lambda u_w: transmit_gain(cfg.transmitter, u_w @ pose.rot_wa),
        tx_w=pose.to_world(np.asarray(cfg.transmitter.offset_array_m, float)),
        rx_w=pose.to_world(array.positions_a + errors.position_a),
        vel_platform=pose.velocity_w, look_w=pose.rot_wa[:, 0], axis_w=pose.rot_wa[:, 1], pattern=cfg.array.pattern,
        doppler_model=cfg.compute.doppler_model, tolerance=cfg.compute.tolerance,
        memory_cap_mb=cfg.compute.memory_cap_mb, single_precision=cfg.compute.single_precision_accumulation,
        device=cfg.compute.device)
    return PingSetup(cfg, medium, pose, array, errors, plan, n, backend, note)


def synthesize_echoes(setup: PingSetup, report: Reporter, include=("target", "seafloor"),
                      log: list[str] | None = None) -> tuple[np.ndarray, int]:
    """One-sided DFT (M, n_syn//2 + 1) of the echo pressure at ideal elements, uPa, and the path count.

    If a GPU runs out of memory before the seafloor starts, the CPU takes over and ``log`` says so.
    """
    cfg, plan = setup.cfg, replace(setup.plan, check=report.check)
    total, paths = None, 0
    if "target" in include and cfg.targets:
        kernel = make_kernel("direct", setup.backend, plan.device)
        kernel.begin(plan)
        rng = np.random.default_rng([cfg.seed, 23])
        for i, t in enumerate(cfg.targets):
            report.update("targets", i / len(cfg.targets), f"target {t.id}")
            kernel.add(target_scatterers(t, setup.blockers, plan.tx_w, plan.c, rng))
        total = kernel.finish().data              # the direct kernel covers every bin
    if total is None:
        total = np.zeros((plan.num_elements, plan.n_syn // 2 + 1), complex)
    floor = setup.seafloor if "seafloor" in include else None
    if floor is not None and floor.num_rings > 0:
        bounds = floor.eta_bounds(plan.rx_w, plan.vel_platform, plan.doppler_model)
        kernel = make_kernel("spectral", setup.backend, plan.device)
        report.update("seafloor", 0.0, f"{floor.num_scatterers:,} scatterers, {kernel.name}")
        try:
            kernel.begin(replace(plan, eta_bounds=bounds))
        except MemoryError as exc:
            if setup.backend != "torch":
                raise
            kernel = make_kernel("spectral", cpu_backend())
            if log is not None:
                log.append(f"{exc}; used {kernel.name} instead")
            kernel.begin(replace(plan, eta_bounds=bounds))
        # Short batches keep progress smooth and cancel responsive.
        for batch, done in floor.batches(min(kernel.batch_size, 50_000)):
            kernel.add(batch)
            report.update("seafloor", 0.95 * done, f"{100 * done:.0f}% of the seafloor")
        paths = kernel.paths_done
        kernel.add_to(total)
    return total, paths


def receive(setup: PingSetup, echoes: np.ndarray, noise_seed: int | None, report: Reporter | None = None, *,
            overwrite: bool = False) -> tuple[np.ndarray, float, int, np.ndarray]:
    """Element errors, noise, hydrophone, bandpass, TVG and ADC.

    Returns ADC codes (M, N), volts per LSB, clipped samples and the TVG curve in dB. ``noise_seed`` None leaves the
    noise out. ``overwrite`` works inside ``echoes`` and destroys them, which saves a copy of the whole record.
    """
    cfg, plan, n = setup.cfg, setup.plan, setup.num_samples
    err = setup.errors
    if report:
        report.update("noise", 0.0, "element errors and noise")
    check = report.check if report else never
    spec = echoes if overwrite else echoes.copy()
    if cfg.noise_field.enabled and noise_seed is not None:
        add_noise(spec, cfg.noise_field, setup.noise_density, fs=plan.fs, n=plan.n_syn,
                  positions_m=setup.array.positions_a, c=plan.c, excess_db=err.noise_excess_db,
                  rng=np.random.default_rng([noise_seed, 31]), check=check)
    spec *= err.response[:, None]
    if report:
        report.update("receiver", 0.0, "bandpass, TVG and ADC")
    # The samples replace the spectrum they come from: M complex bins have room for 2 M real samples.
    volts = spec.view(np.float64)[:, :n]
    scale, sos = volts_per_upa(cfg.receiver), bandpass_sos(cfg.receiver, plan.fs)
    tvg = tvg_curve_db(cfg.receiver.tvg, np.arange(n) / plan.fs, plan.c, plan.alpha0)
    gain = 10.0 ** (tvg / 20.0)
    blocks = [slice(i, i + _ROWS) for i in range(0, plan.num_elements, _ROWS)]
    peak = 0.0
    for b in blocks:
        check()
        v = sfft.irfft(spec[b], plan.n_syn, axis=1, workers=-1)[:, :n] * scale
        if sos is not None:
            v = sosfilt(sos, v, axis=1)
        v *= gain
        peak = max(peak, float(np.max(np.abs(v))))
        volts[b] = v
    adc, clipped = np.empty(volts.shape, np.int32), 0
    for b in blocks:
        check()
        adc[b], lsb, lost = quantize(volts[b], cfg.receiver.adc, peak)
        clipped += lost
    return adc, lsb, clipped, tvg


def simulate(cfg: SimConfig, *, progress: ProgressFn | None = None, cancel: CancelToken | None = None,
             setup: PingSetup | None = None) -> PingResult:
    """Simulate one ping and return element-level raw data with ground truth."""
    report = Reporter(progress, cancel, STAGES)
    setup = setup or prepare(cfg)
    log = [setup.backend_note]
    marks = [("start", time.perf_counter())]

    echoes, paths = synthesize_echoes(setup, report, log=log)
    marks.append(("echoes", time.perf_counter()))
    adc, lsb, clipped, tvg = receive(setup, echoes, cfg.seed, report, overwrite=True)
    del echoes
    marks.append(("receiver", time.perf_counter()))
    iq = None
    if cfg.receiver.iq_enabled:
        report.update("receiver", 0.6, "IQ down-conversion")
        iq = down_convert(adc, cfg.waveform.center_frequency_hz, setup.plan.fs, cfg.receiver.iq_sample_rate_hz,
                          scale=lsb, check=report.check)
    marks.append(("iq", time.perf_counter()))
    report.update("truth", 0.0, "ground truth")
    truth = ground_truth(setup, report.check)
    marks.append(("truth", time.perf_counter()))
    if clipped:
        log.append(f"{clipped:,} samples clipped at the ADC ({100 * clipped / adc.size:.3f}%)")
    report.update("truth", 1.0, "done")
    stats = RunStats(setup.backend, report.elapsed, report.peak_mb, report.peak_mb - report.start_mb, clipped, paths,
                     {b[0]: b[1] - a[1] for a, b in zip(marks[:-1], marks[1:])}, log)
    return PingResult(adc, lsb, iq, 0.0, setup.plan.fs, cfg.receiver.iq_sample_rate_hz, tvg, truth, stats)


def target_truth(setup: PingSetup, index: int) -> TargetTruth:
    """Exact geometry, expected image position, level and SNR of one target."""
    cfg, plan, pose, c = setup.cfg, setup.plan, setup.pose, setup.medium.c
    t = cfg.targets[index]
    p0, v = np.asarray(t.position_ned_m, float), np.asarray(t.velocity_ned_mps, float)
    model = cfg.compute.doppler_model
    center = solve_paths(p0, v, plan.tx_w, pose.origin_w, plan.vel_platform, c, model)
    t_b = float(center.t_bounce[0])
    rel = pose.to_array(p0 + v * t_b - pose.velocity_w * t_b)
    r, az, el, cone = (float(q[0]) for q in bearing_elevation_cone(rel))

    eta = float(center.eta[0, 0])
    shift_s, loss_db = plan.pulse.doppler_response(eta)
    image_range = c * float(center.tau[0, 0]) / 2
    # Bearing seen by a beamformer that assumes a static scene: direction at reception, corrected
    # for the change of arrival time along a moving array.
    u_rx = center.u_rx[0, 0]
    sin_img = float(u_rx @ plan.axis_w) / (1 + float(u_rx @ plan.vel_platform) / c)

    nominal = pose.to_world(setup.array.positions_a)
    pa = solve_paths(p0, v, plan.tx_w, nominal, plan.vel_platform, c, model)
    gain = element_gain(plan.pattern, pa.u_rx[:, 0] @ plan.look_w, pa.u_rx[:, 0] @ plan.axis_w, plan.wavelength)
    amp = (plan.source_peak * 10 ** (t.target_strength_db / 20) * plan.transmit_gain(pa.u_tx)[0]
           / (pa.r_tx[0] * pa.r_rx[:, 0]) * 10 ** (-plan.alpha0 * (pa.r_tx[0] + pa.r_rx[:, 0]) / 20) * gain)
    level = float(amp_to_db(np.mean(amp)) - 10 * np.log10(2)) if np.any(amp) else float("-inf")
    band = plan.pulse.effective_bandwidth
    density = float(setup.noise_density(plan.pulse.f0))
    noisy = cfg.noise_field.enabled
    snr_el = level - density - 10 * np.log10(band) if noisy else float("inf")
    snr_out = output_snr_db(setup, amp, image_range, sin_img, loss_db) if np.any(amp) else float("-inf")

    hidden = any(bool(b.blocks(plan.tx_w, (p0 + v * t_b)[None])[0]) for b in setup.blockers if b.target_id != t.id)
    loops = []
    own = next((b for b in setup.blockers if b.target_id == t.id), None)
    if own is not None and cfg.reverberation.shadow_mode != "off":
        loops = shadow_loops(own, plan.tx_w, cfg.environment.water_depth_m, cfg.receiver.record_range_m)
    return TargetTruth(
        id=t.id, name=t.name, position_ned_m=[float(q) for q in p0],
        slant_range_m=float(np.linalg.norm(p0 - pose.origin_w)), range_at_reflection_m=r, azimuth_deg=az,
        elevation_deg=el, cone_angle_deg=cone, radial_speed_mps=float((eta - 1) * c / 2), doppler_factor=eta,
        image_range_m=image_range, image_cone_deg=float(np.degrees(np.arcsin(np.clip(sin_img, -1, 1)))),
        doppler_range_shift_m=shift_s * c / 2, doppler_loss_db=loss_db, target_strength_db=t.target_strength_db,
        echo_level_db=level, element_snr_db=float(snr_el), output_snr_db=float(snr_out), occluded=hidden,
        in_record=bool(pa.tau.max() + plan.pulse.duration / eta <= setup.num_samples / plan.fs),
        delays_s=[float(q) for q in pa.tau[:, 0]], shadow_outline_ne_m=loops[0].tolist() if loops else [],
        shadow_parts_ne_m=[q.tolist() for q in loops[1:]], shape=t.shape,
        size_m=None if own is None else [float(q) for q in 2 * own.half], model=None if own is None else own.model)


def ground_truth(setup: PingSetup, check: Check = never) -> GroundTruth:
    def one(i: int) -> TargetTruth:
        check()
        return target_truth(setup, i)

    floor = setup.seafloor
    length = setup.array.aperture_m + setup.array.mean_spacing_m
    bw = np.degrees(0.886 * setup.plan.wavelength / length) if length > 0 else 360.0
    return GroundTruth(
        targets=[one(i) for i in range(len(setup.cfg.targets))], sound_speed_mps=setup.medium.c,
        absorption_db_per_km=setup.plan.alpha0 * 1e3,
        noise_density_db=float(setup.noise_density(setup.plan.pulse.f0)) if setup.cfg.noise_field.enabled else float(
            "-inf"),
        range_cell_m=setup.range_cell_m, beamwidth_deg=float(bw),
        seafloor_cells=floor.num_cells if floor else 0, seafloor_scatterers=floor.num_scatterers if floor else 0,
        dead_channels=setup.errors.dead.tolist(), noisy_channels=setup.errors.noisy.tolist())
