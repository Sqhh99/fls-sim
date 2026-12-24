"""One call from raw data to a calibrated sonar image."""

from __future__ import annotations

import time
from collections.abc import Callable, Iterable

import numpy as np
from scipy.ndimage import map_coordinates

from ..beamforming.image import beamform_image
from ..beamforming.registry import ALGORITHMS
from ..beamforming.spectral import is_even_line
from ..config.models import SimConfig
from ..engine import PingSetup, prepare
from ..geometry.frames import ArrayPose
from ..progress import CancelToken, ProgressFn, Reporter
from ..results import PingResult, SonarImage
from .matched_filter import compress


def image_axes(cfg: SimConfig, setup: PingSetup) -> tuple[np.ndarray, np.ndarray]:
    """Ranges and sines of bearing of the image."""
    im = cfg.imaging
    if im.max_range_m <= im.min_range_m:
        raise ValueError("imaging.max_range_m must exceed min_range_m")
    step = im.range_step_m or setup.range_cell_m / 3
    r = np.arange(im.min_range_m, min(im.max_range_m, cfg.receiver.record_range_m) + step / 2, step)
    half = np.sin(np.radians(im.sector_deg / 2))
    return r, np.linspace(-half, half, im.num_beams)


def form_image(ping: PingResult, cfg: SimConfig, *, source: str = "adc", progress: ProgressFn | None = None,
               cancel: CancelToken | None = None, setup: PingSetup | None = None) -> SonarImage:
    """Matched filter and the configured beamformer with the nominal array geometry."""
    return form_images(ping, cfg, [cfg.imaging.beamformer.method], source=source, progress=progress, cancel=cancel,
                       setup=setup)[0]


def form_images(ping: PingResult, cfg: SimConfig, methods: Iterable[str], *, source: str = "adc",
                progress: ProgressFn | None = None, cancel: CancelToken | None = None, setup: PingSetup | None = None,
                on_image: Callable[[SonarImage], None] | None = None, keep: bool = True) -> list[SonarImage]:
    """One image per algorithm from the same ping, on the same grid and with the parameters in ``cfg``.

    ``on_image`` receives every image as soon as it is ready. With ``keep`` False that is the only way to get them, and
    the list stays empty, so that not all images have to be in memory at once.
    """
    methods = list(methods)
    unknown = [m for m in methods if m not in ALGORITHMS]
    if unknown:
        raise ValueError(f"unknown beamformer {unknown[0]!r}")
    report = Reporter(progress, cancel, {"matched filter": 1.0, **{m: 4.0 for m in methods}})
    setup = setup or prepare(cfg)
    r, u = image_axes(cfg, setup)
    if any(ALGORITHMS[m].needs_ula for m in methods) and not is_even_line(setup.array.positions_a):
        raise ValueError("the FFT beamformer needs evenly spaced elements on a line")
    if setup.array.positions_a.shape[0] < 2 and any(m != "das" for m in methods):
        raise ValueError("beamformers other than delay-and-sum need at least 2 elements")
    report.update("matched filter", 0.0, "matched filter")
    comp = compress(ping, cfg, source, report.check)
    samples, out = None, []
    for i, m in enumerate(methods):
        name = ALGORITHMS[m].name
        report.update(m, 0.0, f"beamforming: {name}")
        if samples is None and ALGORITHMS[m].needs_samples:
            samples = comp.full()
        start = time.perf_counter()
        im = cfg.imaging.model_copy(update={"beamformer": cfg.imaging.beamformer.model_copy(update={"method": m})})
        data = beamform_image(setup, comp, im, r, u, samples=samples, check=report.check,
                              tick=lambda f, m=m, name=name: report.update(m, f, f"beamforming: {name}"))
        image = SonarImage(np.asarray(data, np.complex64), r, u, m, ALGORITHMS[m].quantity, time.perf_counter() - start)
        if not any(ALGORITHMS[q].needs_samples for q in methods[i + 1:]):
            samples = None
        report.check()
        if keep:
            out.append(image)
        if on_image is not None:
            on_image(image)
    report.update(methods[-1] if methods else "matched filter", 1.0, "done")
    return out


def image_coordinates(cfg: SimConfig, points_ned) -> tuple[np.ndarray, np.ndarray]:
    """Range and sine of bearing at which world points appear in an image."""
    a = ArrayPose.from_config(cfg.platform, cfg.array).to_array(np.atleast_2d(np.asarray(points_ned, float)))
    r = np.linalg.norm(a, axis=1)
    return r, a[:, 1] / np.maximum(r, 1e-12)


def seafloor_drape(cfg: SimConfig, range_m: np.ndarray, sin_bearing: np.ndarray, values: np.ndarray, width: int = 800
                   ) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Image ``values`` (ranges, beams) laid on the flat seafloor: grid (north, east), north and east coordinates.

    A linear array cannot tell depths apart, so echoes from above the seafloor appear where the seafloor has the same
    range and bearing. Points outside the image are NaN.
    """
    pose = ArrayPose.from_config(cfg.platform, cfg.array)
    depth, reach = cfg.environment.water_depth_m, float(range_m[-1])
    az = pose.look_azimuth_rad + np.radians(np.linspace(-90, 90, 73))
    edge = pose.origin_w[:2] + reach * np.stack([np.cos(az), np.sin(az)], 1)
    low, high = np.minimum(edge.min(0), pose.origin_w[:2]), np.maximum(edge.max(0), pose.origin_w[:2])
    step = float((high - low).max()) / (width - 1)
    north, east = np.arange(low[0], high[0] + step, step), np.arange(low[1], high[1] + step, step)
    nn, ee = np.meshgrid(north, east, indexing="ij")
    points = np.column_stack([nn.ravel(), ee.ravel(), np.full(nn.size, depth)])
    r, u = image_coordinates(cfg, points)
    i = (r - range_m[0]) / (range_m[1] - range_m[0])
    j = (u - sin_bearing[0]) / (sin_bearing[1] - sin_bearing[0])
    grid = map_coordinates(values, [i, j], order=1, mode="nearest").astype(np.float32)
    ahead = pose.to_array(points)[:, 0] > 0
    grid[~ahead | (i < 0) | (i > range_m.size - 1) | (j < 0) | (j > sin_bearing.size - 1)] = np.nan
    return grid.reshape(nn.shape), north, east
