"""Numba traversal of the triangle tree. Imported only when Numba is installed.

One thread per call: previews and simulations may trace rays at the same time, which parallel Numba loops do not allow.
"""

from __future__ import annotations

import numba as nb
import numpy as np


@nb.njit(cache=True, nogil=True)
def any_hit(origin, d, limit, lo, hi, first_leaf, planes, height, leaf, slack):
    out = np.zeros(d.shape[0], np.bool_)
    stack = np.empty(64, np.int64)
    for k in range(d.shape[0]):
        dx, dy, dz = d[k, 0], d[k, 1], d[k, 2]
        ix = 1.0 / (dx if abs(dx) >= 1e-300 else 1e-300)
        iy = 1.0 / (dy if abs(dy) >= 1e-300 else 1e-300)
        iz = 1.0 / (dz if abs(dz) >= 1e-300 else 1e-300)
        stack[0], top = 0, 1
        while top > 0 and not out[k]:
            top -= 1
            node = stack[top]
            near, far = 0.0, limit
            for axis, inv in ((0, ix), (1, iy), (2, iz)):
                a, b = (lo[node, axis] - origin[axis]) * inv, (hi[node, axis] - origin[axis]) * inv
                near, far = max(near, min(a, b)), min(far, max(a, b))
            if far < near:
                continue
            if node < first_leaf:
                stack[top], stack[top + 1] = 2 * node + 1, 2 * node + 2
                top += 2
                continue
            for i in range((node - first_leaf) * leaf, (node - first_leaf + 1) * leaf):
                p = planes[i]
                det = dx * p[0, 0] + dy * p[0, 1] + dz * p[0, 2]
                size = abs(det)
                if size == 0.0:
                    continue
                sign = 1.0 if det > 0 else -1.0
                u = sign * (dx * p[1, 0] + dy * p[1, 1] + dz * p[1, 2])
                v = sign * (dx * p[2, 0] + dy * p[2, 1] + dz * p[2, 2])
                t = sign * height[i]
                if u >= -slack * size and v >= -slack * size and u + v <= (1 + slack) * size and 0 < t < limit * size:
                    out[k] = True
                    break
    return out
