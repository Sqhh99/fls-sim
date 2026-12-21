"""One call from raw data to a calibrated sonar image."""

from __future__ import annotations

import numpy as np

from ..config.models import SimConfig
from ..engine import PingSetup, prepare
from ..geometry.frames import ArrayPose
from ..progress import CancelToken, ProgressFn, Reporter
from ..results import PingResult, SonarImage
from ..verify.theory import array_weights
from .beamformer import beamform
from .matched_filter import compress


def form_image(ping: PingResult, cfg: SimConfig, *, source: str = "adc", progress: ProgressFn | None = None,
               cancel: CancelToken | None = None, setup: PingSetup | None = None) -> SonarImage:
    """Matched filter and focused beamforming with the nominal array geometry."""
    report = Reporter(progress, cancel, {"matched filter": 1.0, "beamforming": 4.0})
    setup = setup or prepare(cfg)
    im = cfg.imaging
    if im.max_range_m <= im.min_range_m:
        raise ValueError("imaging.max_range_m must exceed min_range_m")
    report.update("matched filter", 0.0, "matched filter")
    comp = compress(ping, cfg, source)
    z, rate = comp.full()
    step = im.range_step_m or setup.range_cell_m / 3
    r = np.arange(im.min_range_m, min(im.max_range_m, cfg.receiver.record_range_m) + step / 2, step)
    half = np.sin(np.radians(im.sector_deg / 2))
    u = np.linspace(-half, half, im.num_beams)
    pos = setup.array.positions_a
    data = beamform(z, rate, 0.0, pos, setup.tx_a, array_weights(im, pos), r, u, setup.medium.c, comp.f_ref,
                    comp.half_pulse, backend=setup.backend,
                    tick=lambda f: report.update("beamforming", f, "beamforming"))
    report.update("beamforming", 1.0, "done")
    return SonarImage(data, r, u)


def image_coordinates(cfg: SimConfig, points_ned) -> tuple[np.ndarray, np.ndarray]:
    """Range and sine of bearing at which world points appear in an image."""
    a = ArrayPose.from_config(cfg.platform, cfg.array).to_array(np.atleast_2d(np.asarray(points_ned, float)))
    r = np.linalg.norm(a, axis=1)
    return r, a[:, 1] / np.maximum(r, 1e-12)
