"""Quality of a finished image at every target, to compare imaging algorithms."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from ..config.models import SimConfig
from ..engine import PingSetup, prepare
from ..processing.imaging import image_coordinates
from ..results import GroundTruth, SonarImage

NAN = float("nan")


@dataclass(frozen=True)
class ImageMetrics:
    """Read from the image grid itself, so the grid spacing limits what can be seen. NaN where undefined."""

    id: str
    level_error_db: float        # peak against the true echo level; NaN if the image shows no level
    range_error_m: float
    bearing_error_deg: float
    range_width_m: float         # full width at half amplitude (-6 dB)
    bearing_width_deg: float
    sidelobe_db: float           # highest value in the range row outside the main lobe, relative to the peak
    contrast_db: float           # peak over the median around the target
    shadow_db: float             # seafloor beside the shadow over seafloor in the shadow, mean power
    row: int                     # image index of the peak
    column: int


def beams_per_cell(image: SonarImage, setup: PingSetup) -> float:
    """Beams per bearing resolution cell. High-resolution methods need about five."""
    u = image.sin_bearing
    return setup.sine_cell / (u[1] - u[0]) if u.size > 1 else 1.0


def _half_width(a: np.ndarray, x: np.ndarray, k: int) -> float:
    """Full width of the peak at index k where the amplitude falls to one half. NaN at the edge of the image."""
    ends = []
    for step in (-1, 1):
        i = k
        while 0 <= i + step < a.size and a[i + step] > a[k] / 2:
            i += step
        j = i + step
        if not 0 <= j < a.size:
            return NAN
        ends.append(x[i] + (x[j] - x[i]) * (a[i] - a[k] / 2) / (a[i] - a[j]))
    return float(abs(ends[1] - ends[0]))


def _sidelobe_db(a: np.ndarray, k: int) -> float:
    left = right = k
    while left > 0 and a[left - 1] <= a[left]:
        left -= 1
    while right < a.size - 1 and a[right + 1] <= a[right]:
        right += 1
    side = max(a[:left].max(initial=0.0), a[right + 1:].max(initial=0.0))
    return float(20 * np.log10(side / a[k])) if side > 0 else float("-inf")


def _vertex(a: np.ndarray, x: np.ndarray, k: int) -> float:
    if not 0 < k < a.size - 1:
        return float(x[k])
    den = a[k - 1] - 2 * a[k] + a[k + 1]
    return float(x[k] + (np.clip(0.5 * (a[k - 1] - a[k + 1]) / den, -0.5, 0.5) if den else 0.0) * (x[k + 1] - x[k]))


def _inside(px: np.ndarray, py: np.ndarray, outline: np.ndarray) -> np.ndarray:
    """Points inside a polygon (N, 2), by counting edge crossings."""
    out = np.zeros(np.broadcast(px, py).shape, bool)
    for (x0, y0), (x1, y1) in zip(outline, np.roll(outline, -1, axis=0)):
        if y0 != y1:
            out ^= ((y0 > py) != (y1 > py)) & (px < (x1 - x0) * (py - y0) / (y1 - y0) + x0)
    return out


def _shadow_masks(image: SonarImage, truth: GroundTruth, cfg: SimConfig) -> dict[str, np.ndarray]:
    masks = {}
    if cfg.reverberation.enabled:
        r, u = image.range_m[:, None], image.sin_bearing[None]
        for t in truth.targets:
            if len(t.shadow_outline_ne_m) > 2:
                ne = np.array(t.shadow_outline_ne_m)
                rr, uu = image_coordinates(cfg, np.column_stack([ne, np.full(len(ne), cfg.environment.water_depth_m)]))
                masks[t.id] = _inside(u, r, np.column_stack([uu, rr]))
    return masks


def _shadow_db(power: np.ndarray, own: np.ndarray, any_shadow: np.ndarray) -> float:
    rows = np.flatnonzero(own.any(1))
    cols = np.flatnonzero(own.any(0))
    if own.sum() < 50 or rows.size == 0:
        return NAN
    width = cols[-1] - cols[0] + 1
    near = np.zeros(own.shape[1], bool)
    near[max(0, cols[0] - width - 2):cols[-1] + width + 3] = True
    beside = near[None] & own.any(1)[:, None] & ~any_shadow
    if beside.sum() < 50:
        return NAN
    dark, bright = power[own].mean(), power[beside].mean()
    return float(10 * np.log10(bright / dark)) if dark > 0 and bright > 0 else float("inf") if bright > 0 else NAN


def measure_image(image: SonarImage, truth: GroundTruth, cfg: SimConfig, setup: PingSetup | None = None) -> list[ImageMetrics]:
    """Metrics at every target that is recorded, not hidden and inside the image."""
    setup = setup or prepare(cfg)
    r, u, a = image.range_m, image.sin_bearing, np.abs(image.data)
    if r.size < 2 or u.size < 2:
        return []
    dr, du = r[1] - r[0], u[1] - u[0]
    cell_r, cell_u = max(1, round(setup.range_cell_m / dr)), max(1, round(setup.sine_cell / du))
    spread = {t.id for t in cfg.targets if t.echo_model == "highlights"}
    masks = _shadow_masks(image, truth, cfg)
    any_shadow = np.logical_or.reduce(list(masks.values())) if masks else None
    out = []
    for t in truth.targets:
        r0, u0 = t.image_range_m + t.doppler_range_shift_m, float(np.sin(np.radians(t.image_cone_deg)))
        i0, j0 = int(round((r0 - r[0]) / dr)), int(round((u0 - u[0]) / du))
        if t.occluded or not t.in_record or not (0 <= i0 < r.size and 0 <= j0 < u.size):
            continue
        shadow = _shadow_db(a.astype(float)**2, masks[t.id], any_shadow) if t.id in masks else NAN
        near_i, near_j = max(2, int(1.5 * cell_r)), max(1, int(1.5 * cell_u))
        top, left = max(0, i0 - near_i), max(0, j0 - near_j)
        box = a[top:i0 + near_i + 1, left:j0 + near_j + 1]
        i, j = np.unravel_index(int(np.argmax(box)), box.shape)
        i, j = int(i) + top, int(j) + left
        if a[i, j] <= 1e-9:                                    # nothing at all, as sparse methods can return
            out.append(ImageMetrics(t.id, *[NAN] * 7, shadow, i0, j0))
            continue
        top, left = max(0, i - 10 * cell_r), max(0, j - 10 * cell_u)
        around = a[top:i + 10 * cell_r + 1, left:j + 10 * cell_u + 1].copy()
        keep = np.ones(around.shape, bool)
        keep[max(0, i - top - 3 * cell_r):i - top + 3 * cell_r + 1, max(0, j - left - 3 * cell_u):j - left + 3 * cell_u + 1] = False
        back = float(np.median(around[keep])) if keep.any() else 0.0
        peak = float(20 * np.log10(a[i, j]) - 10 * np.log10(2))
        at = _vertex(a[i], u, j)
        out.append(ImageMetrics(
            t.id, peak - t.echo_level_db - t.doppler_loss_db if image.calibrated and t.id not in spread else NAN,
            _vertex(a[:, j], r, i) - r0, float(np.degrees(np.arcsin(np.clip(at, -1, 1)))) - t.image_cone_deg,
            _half_width(a[:, j], r, i), float(np.degrees(_half_width(a[i], u, j) / np.sqrt(max(1 - at * at, 1e-6)))),
            _sidelobe_db(a[i], j), float(20 * np.log10(a[i, j] / back)) if back > 1e-9 * a[i, j] else float("inf"), shadow, i, j))
    return out
