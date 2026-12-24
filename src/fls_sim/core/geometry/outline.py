"""Outlines of regions that are known as intervals along a sweep.

Shadows and silhouettes of a body that is not convex can have holes and separate parts, so an outline is a list
of closed loops. A point is inside when it lies inside an odd number of them.
"""

from __future__ import annotations

import numpy as np

Runs = list[tuple[float, float]]
_NEAR, _FAR = 0, 1


def trace(columns: list[Runs]) -> list[list[tuple[int, float]]]:
    """Closed loops of (column, value) around the region covered by the sorted, disjoint runs of every column.

    Runs of neighboring columns that overlap belong together. Every end of a run gets one link towards the column
    before (slot 0) and one towards the column after (slot 1), so the links always form closed loops.
    """
    links: dict = {}

    def join(a, b) -> None:
        links[a], links[b] = b, a

    for i in range(-1, len(columns)):
        sides = [(run, i + s, k) for s in (0, 1) if 0 <= i + s < len(columns) for k, run in enumerate(columns[i + s])]
        groups, end = [], -np.inf
        for (lo, hi), c, k in sorted(sides):
            if not groups or lo > end:
                groups.append(([], []))
                end = hi
            groups[-1][c - i].append((c, k))
            end = max(end, hi)
        for left, right in groups:
            if left and right:
                join((left[0], _NEAR, 1), (right[0], _NEAR, 0))
                join((left[-1], _FAR, 1), (right[-1], _FAR, 0))
            else:                                   # the region starts or ends between these columns
                (only,), slot = (left, 1) if left else (right, 0)
                join((only, _NEAR, slot), (only, _FAR, slot))
            for side, slot in ((left, 1), (right, 0)):
                for a, b in zip(side[:-1], side[1:]):
                    join((a, _FAR, slot), (b, _NEAR, slot))
    loops, seen = [], set()
    for i, runs in enumerate(columns):
        for k in range(len(runs)):
            for end in (_NEAR, _FAR):
                node, slot, loop = ((i, k), end), 1, []
                while node not in seen:
                    seen.add(node)
                    (c, r), e = node
                    loop.append((c, columns[c][r][e]))
                    *node, slot = links[(*node, slot)]
                    node, slot = tuple(node), 1 - slot
                if loop:
                    loops.append(loop)
    return loops


def silhouette(points: np.ndarray, faces: np.ndarray, columns: int = 160) -> list[np.ndarray]:
    """Loops (N, 2) around the union of triangles with corners ``points`` (V, 2)."""
    low, high = points[faces].min((0, 1)), points[faces].max((0, 1))
    if not np.all(high > low):
        return []
    margin = 1e-6 * (high[0] - low[0])
    x = np.linspace(low[0] + margin, high[0] - margin, columns)
    t = points[faces]
    t = np.take_along_axis(t, np.argsort(t[..., 0], axis=1)[..., None], axis=1)
    first, last = np.searchsorted(x, t[:, 0, 0]), np.searchsorted(x, t[:, 2, 0], side="right")
    count = last - first
    tri = np.repeat(np.arange(len(t)), count)
    col = np.arange(count.sum()) - np.repeat(np.cumsum(count) - count, count) + np.repeat(first, count)
    (x0, y0), (x1, y1), (x2, y2) = (t[tri, k].T for k in range(3))
    at = x[col]

    def lerp(xa, ya, xb, yb):
        return ya + (yb - ya) * np.clip((at - xa) / np.maximum(xb - xa, 1e-300), 0, 1)

    long, short = lerp(x0, y0, x2, y2), np.where(at < x1, lerp(x0, y0, x1, y1), lerp(x1, y1, x2, y2))
    lo, hi = np.minimum(long, short), np.maximum(long, short)
    # Union per column: with every column on its own stretch of the axis, one running maximum serves them all.
    step = 2 * (high[1] - low[1])
    order = np.lexsort((lo, col))
    col, lo, hi = col[order], lo[order], hi[order]
    base = col * step - low[1]
    reach = np.maximum.accumulate(hi + base)
    new = np.ones(lo.size, bool)
    new[1:] = (lo + base)[1:] > reach[:-1] + 1e-6 * step
    start = np.flatnonzero(new)
    top = np.append(start[1:], lo.size) - 1
    runs: list[Runs] = [[] for _ in x]
    for c, a, b in zip(col[start], lo[start], reach[top] - base[top]):
        runs[c].append((float(a), float(b)))
    return [np.array([(x[c], v) for c, v in loop]) for loop in trace(runs) if len(loop) > 2]


def largest_first(loops: list[np.ndarray]) -> list[np.ndarray]:
    def area(p: np.ndarray) -> float:
        q = p - p[0]
        return abs(float(np.sum(q[:-1, 0] * q[1:, 1] - q[1:, 0] * q[:-1, 1])))

    return sorted(loops, key=area, reverse=True)


def join_loops(loops: list[np.ndarray]) -> np.ndarray:
    """All loops in one (N, 2) array with a row of NaN between them."""
    gap = np.full((1, 2), np.nan)
    parts = [q for p in loops for q in (gap, p)][1:]
    return np.concatenate(parts) if parts else np.empty((0, 2))


def split_loops(outline: np.ndarray) -> list[np.ndarray]:
    """Undo :func:`join_loops`."""
    outline = np.asarray(outline, float).reshape(-1, 2)
    cuts = np.flatnonzero(np.isnan(outline[:, 0]))
    return [p[~np.isnan(p[:, 0])] for p in np.split(outline, cuts) if len(p) > 1]


def points_inside(px: np.ndarray, py: np.ndarray, outline: np.ndarray) -> np.ndarray:
    """Points inside a polygon (N, 2), by counting edge crossings."""
    out = np.zeros(np.broadcast(px, py).shape, bool)
    for (x0, y0), (x1, y1) in zip(outline, np.roll(outline, -1, axis=0)):
        if y0 != y1:
            out ^= ((y0 > py) != (y1 > py)) & (px < (x1 - x0) * (py - y0) / (y1 - y0) + x0)
    return out
