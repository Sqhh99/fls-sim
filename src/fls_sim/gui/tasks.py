"""What the background worker runs. Plain functions on the core API, without any Qt."""

from __future__ import annotations

from dataclasses import replace
from typing import Callable

from ..core.api import (CancelToken, PingResult, ProgressEvent, SimConfig, VerificationReport, form_image, golden_scene,
                        measure, simulate, verify)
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


def golden(cfg: SimConfig, trials: int = 50, *, progress: Progress, cancel: CancelToken) -> VerificationReport:
    """Golden reference and physics checks for this array, pulse, water and receiver."""
    return verify(golden_scene(cfg), trials=trials, progress=progress, cancel=cancel)
