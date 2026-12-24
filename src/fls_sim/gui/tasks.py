"""What the background worker runs. Plain functions on the core API."""

from __future__ import annotations

from dataclasses import dataclass, replace
from pathlib import Path
from typing import Callable

import numpy as np

from ..core.api import (CancelToken, ImageMetrics, PingResult, ProgressEvent, SimConfig, SonarImage, VerificationReport,
                        beams_per_cell, export_matlab, form_image, form_images, golden_scene, measure, measure_image, prepare,
                        simulate, verify)
from .display import Display, prepare_display
from .state import Results

Progress = Callable[[ProgressEvent], None]


def _part(progress: Progress, low: float, high: float) -> Progress:
    """Map the progress of one step onto its share of the whole task."""
    return lambda e: progress(replace(e, fraction=low + (high - low) * e.fraction))


def run(cfg: SimConfig, *, progress: Progress, cancel: CancelToken) -> Results:
    return Results(cfg, simulate(cfg, progress=progress, cancel=cancel))


def closed_loop(cfg: SimConfig, ping: PingResult | None, *, progress: Progress, cancel: CancelToken) -> Results:
    """Simulate if needed, then matched filter, beamform and measure every target."""
    start = 0.0
    if ping is None:
        start = 0.7
        ping = simulate(cfg, progress=_part(progress, 0.0, start), cancel=cancel)
    middle = start + (1 - start) * 0.6
    image = form_image(ping, cfg, progress=_part(progress, start, middle), cancel=cancel)
    found = measure(ping, cfg, progress=_part(progress, middle, 1.0), cancel=cancel) if cfg.targets else []
    return Results(cfg, ping, image, tuple(found))


@dataclass(frozen=True)
class Compared:
    """Image of one algorithm with everything the comparison shows.

    Up to 28 of these stay in memory, so ``image`` holds magnitudes instead of complex values, and ``display`` is compact.
    """

    cfg: SimConfig
    ping: PingResult
    image: SonarImage
    display: Display
    metrics: tuple[ImageMetrics, ...]
    beams_per_cell: float


def compare(cfg: SimConfig, ping: PingResult | None, methods: list[str], deliver: Callable[[Compared], None], *,
            progress: Progress, cancel: CancelToken) -> Results:
    """Image the same ping with several algorithms. ``deliver`` gets every image as soon as it is ready."""
    start = 0.0
    if ping is None:
        start = 0.4
        ping = simulate(cfg, progress=_part(progress, 0.0, start), cancel=cancel)
    setup = prepare(cfg)

    def on_image(image: SonarImage) -> None:
        image = replace(image, data=np.abs(image.data))
        display = prepare_display(image, 900, compact=True)
        cancel.raise_if_cancelled()
        metrics = tuple(measure_image(image, ping.truth, cfg, setup))
        cancel.raise_if_cancelled()
        deliver(Compared(cfg, ping, image, display, metrics, beams_per_cell(image, setup)))

    form_images(ping, cfg, methods, progress=_part(progress, start, 1.0), cancel=cancel, setup=setup, on_image=on_image,
                keep=False)
    return Results(cfg, ping)


def matlab(cfg: SimConfig, ping: PingResult | None, methods: list[str], folder: Path, *, progress: Progress,
           cancel: CancelToken) -> tuple[Results, list[Path]]:
    """MATLAB code of the algorithms with the current settings and the data of this ping."""
    if ping is None:
        ping = simulate(cfg, progress=_part(progress, 0.0, 0.9), cancel=cancel)
    return Results(cfg, ping), export_matlab(cfg, folder, ping=ping, methods=methods, cancel=cancel)


def golden(cfg: SimConfig, trials: int = 50, *, progress: Progress, cancel: CancelToken) -> VerificationReport:
    """Golden reference and physics checks for this array, pulse, water and receiver."""
    return verify(golden_scene(cfg), trials=trials, progress=progress, cancel=cancel)
