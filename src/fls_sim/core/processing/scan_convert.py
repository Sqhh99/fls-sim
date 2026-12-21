"""Polar image to a Cartesian grid for display."""

from __future__ import annotations

import numpy as np
from scipy.ndimage import map_coordinates

from ..results import SonarImage


def scan_convert(image: SonarImage, width: int = 800, values: np.ndarray | None = None
                 ) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Return (grid, x_forward_m, y_starboard_m). Points outside the sector are NaN.

    ``values`` defaults to the level in dB, so a display range can be changed without re-imaging.
    """
    v = image.level_db() if values is None else values
    r, u = image.range_m, image.sin_bearing
    y = np.linspace(r[-1] * u[0], r[-1] * u[-1], width)
    x = np.linspace(0.0, r[-1], max(2, int(round(width * r[-1] / max(y[-1] - y[0], 1e-9)))))
    yy, xx = np.meshgrid(y, x)
    rr = np.hypot(xx, yy)
    uu = np.divide(yy, rr, out=np.zeros_like(rr), where=rr > 0)
    ir = (rr - r[0]) / (r[1] - r[0])
    iu = (uu - u[0]) / (u[1] - u[0])
    grid = map_coordinates(v, [ir, iu], order=1, mode="constant", cval=np.nan)
    outside = (ir < 0) | (ir > r.size - 1) | (iu < 0) | (iu > u.size - 1)
    grid[outside] = np.nan
    return grid, x, y
