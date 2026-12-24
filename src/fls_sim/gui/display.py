"""Preparation of sonar images for drawing. No Qt, so it can run in any thread."""

from __future__ import annotations

from dataclasses import dataclass, replace

import numpy as np

from ..core.api import PingResult, SimConfig, SonarImage, scan_convert

GRID_WIDTH = 1100


@dataclass(frozen=True)
class Display:
    """Image prepared for drawing. Peaks are kept when rows are merged, so small targets stay visible."""

    levels: dict[int, np.ndarray]      # merged rows -> (rows, beams) dB re 1 uPa
    grid: np.ndarray                   # sector image, NaN outside
    grid_range: np.ndarray             # range of every sector pixel, m
    forward: np.ndarray
    starboard: np.ndarray


def merge_rows(level: np.ndarray, k: int) -> np.ndarray:
    """Largest value of every ``k`` rows; the last group may be shorter."""
    return np.maximum.reduceat(level, np.arange(0, level.shape[0], k), axis=0) if k > 1 else level


def prepare_display(image: SonarImage, width: int = GRID_WIDTH, *, compact: bool = False) -> Display:
    """``compact`` keeps one level, fine enough for the 3D scene. It takes a tenth of the memory of all levels."""
    level = image.level_db().astype(np.float32)
    factors = [k for k in (1, 2, 4, 8, 16) if k == 1 or level.shape[0] // k >= (700 if compact else 200)]
    levels = {k: merge_rows(level, k) for k in (factors[-1:] if compact else factors)}
    r, u = image.range_m, image.sin_bearing
    pixel = r[-1] * (u[-1] - u[0]) / width
    k = max(1, int(pixel / (r[1] - r[0])))
    k = min(k, max(1, r.size // 50))
    coarse = merge_rows(level, k)
    centers = r[0] + (np.arange(coarse.shape[0]) * k + (k - 1) / 2) * (r[1] - r[0])
    grid, x, y = scan_convert(replace(image, range_m=centers), width, values=coarse)
    return Display(levels, grid.astype(np.float32), np.hypot(x[:, None], y[None]).astype(np.float32), x, y)


def merged_ranges(image: SonarImage, display: Display, k: int) -> np.ndarray:
    """Center range of every row of ``display.levels[k]``."""
    r = image.range_m
    return r[0] + (np.arange(display.levels[k].shape[0]) * k + (k - 1) / 2) * (r[1] - r[0])


def strength_offset(cfg: SimConfig, ping: PingResult, r: np.ndarray) -> np.ndarray:
    """dB that turn a received level at range ``r`` into the target strength of a point there."""
    r = np.maximum(r, 0.1)
    alpha = ping.truth.absorption_db_per_km / 1e3
    return (40 * np.log10(r) + 2 * alpha * r - cfg.transmitter.source_level_db).astype(np.float32)
