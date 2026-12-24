"""Does a ray hit any triangle? A bounding volume hierarchy with NumPy and Numba traversal.

Triangles are sorted along a space-filling curve and packed into leaves of equal size, which makes the tree
complete: node i has the children 2i + 1 and 2i + 2, and building it takes only array operations.
"""

from __future__ import annotations

from functools import lru_cache

import numpy as np

LEAF = 4
_SLACK = 1e-9           # closes the seams between triangles


class TriangleTree:
    def __init__(self, corners: np.ndarray):
        """``corners`` is (F, 3, 3) with F > 0."""
        low, high = corners.min((0, 1)), corners.max((0, 1))
        size = max(float((high - low).max()), 1e-12)
        q = ((corners.mean(1) - low) / size * 65535).astype(np.uint64)
        code = np.zeros(len(q), np.uint64)
        for bit in range(16):
            for axis in range(3):
                code |= ((q[:, axis] >> np.uint64(bit)) & np.uint64(1)) << np.uint64(3 * bit + axis)
        leaves = 1 << max(0, int(np.ceil(np.log2(len(q) / LEAF))))
        # The last triangle fills up the last leaves; testing it again changes nothing.
        order = np.argsort(code, kind="stable")[np.minimum(np.arange(leaves * LEAF), len(q) - 1)]
        self.corners = corners[order]
        boxes = self.corners.reshape(leaves, LEAF * 3, 3)
        lo, hi = [boxes.min(1) - _SLACK * size], [boxes.max(1) + _SLACK * size]
        while len(lo[0]) > 1:
            lo.insert(0, np.minimum(lo[0][::2], lo[0][1::2]))
            hi.insert(0, np.maximum(hi[0][::2], hi[0][1::2]))
        self.lo, self.hi = np.concatenate(lo), np.concatenate(hi)
        self.first_leaf = leaves - 1

    def blocked(self, origin: np.ndarray, d: np.ndarray, limit: float, use_numba: bool | None = None) -> np.ndarray:
        """True for every ray ``origin + t d[k]`` that meets a triangle at 0 < t < limit."""
        # Moeller and Trumbore's test. All rays share their origin, so each quantity is a dot product of the
        # direction with a vector that depends on the triangle alone.
        v0 = self.corners[:, 0]
        e1, e2, s = self.corners[:, 1] - v0, self.corners[:, 2] - v0, origin - v0
        q = np.cross(s, e1)
        planes = np.stack([np.cross(e2, e1), np.cross(e2, s), q], axis=1)        # (T, 3, 3): determinant, u, v
        height = np.einsum("ki,ki->k", e2, q)
        d = np.ascontiguousarray(d, float)
        fast = _numba() if use_numba is None or use_numba else None
        if fast is not None:
            return fast(np.asarray(origin, float), d, float(limit), self.lo, self.hi, self.first_leaf, planes, height, LEAF, _SLACK)
        return self._numpy(origin, d, limit, planes, height)

    def _numpy(self, origin, d, limit, planes, height) -> np.ndarray:
        hit = np.zeros(len(d), bool)
        inv = 1.0 / np.where(np.abs(d) < 1e-300, 1e-300, d)
        stack = [(0, np.arange(len(d)))]
        with np.errstate(over="ignore", invalid="ignore"):
            while stack:
                node, k = stack.pop()
                k = k[~hit[k]]
                a, b = (self.lo[node] - origin) * inv[k], (self.hi[node] - origin) * inv[k]
                k = k[np.minimum(np.maximum(a, b).min(1), limit) >= np.maximum(np.minimum(a, b).max(1), 0.0)]
                if k.size == 0:
                    continue
                if node < self.first_leaf:
                    stack += [(2 * node + 1, k), (2 * node + 2, k)]
                    continue
                at = slice((node - self.first_leaf) * LEAF, (node - self.first_leaf + 1) * LEAF)
                det, u, v = (d[k] @ planes[at, i].T for i in range(3))
                sign, size = np.sign(det), np.abs(det)
                u, v, t = u * sign, v * sign, height[at] * sign
                hit[k] = ((size > 0) & (u >= -_SLACK * size) & (v >= -_SLACK * size) & (u + v <= (1 + _SLACK) * size)
                          & (t > 0) & (t < limit * size)).any(1)
        return hit


@lru_cache(maxsize=None)
def _numba():
    try:
        from .numba_rays import any_hit
    except Exception:            # not installed, or broken: NumPy gives the same answer
        return None
    return any_hit
