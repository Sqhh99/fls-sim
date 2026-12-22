"""Closed-form ray tests against spheres, boxes and cylinders."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from ..config.models import TargetConfig
from .frames import rotation_rpy

_EPS = 1e-9


@dataclass(frozen=True)
class Blocker:
    """Convex solid. Local axes: x = length axis, y = width, z = down."""

    target_id: str
    kind: str                 # sphere, box, cylinder
    center_w: np.ndarray      # (3,)
    rot_wl: np.ndarray        # (3, 3) local -> world
    half: np.ndarray          # (3,) half extents; cylinder: (half length, radius, radius); sphere: radius in [0]

    @classmethod
    def from_target(cls, t: TargetConfig, center_w=None) -> "Blocker | None":
        if t.shape == "point":
            return None
        l, w, h = t.dimensions_m
        rot = rotation_rpy(0.0, 0.0, t.heading_deg)
        if t.shape == "sphere":
            half = np.array([l / 2] * 3)
        elif t.shape == "box":
            half = np.array([l / 2, w / 2, h / 2])
        else:
            half = np.array([l / 2, w / 2, w / 2])
            if t.cylinder_axis == "vertical":
                rot = rot @ rotation_rpy(0.0, 90.0, 0.0)
        center = np.asarray(t.position_ned_m if center_w is None else center_w, float)
        return cls(t.id, t.shape, center, rot, half)

    @property
    def bounding_radius(self) -> float:
        return float(self.half[0] if self.kind == "sphere" else np.linalg.norm(self.half))

    def blocks(self, origin_w: np.ndarray, points_w: np.ndarray) -> np.ndarray:
        """True where the segment from ``origin_w`` to each point enters the solid before the point."""
        p = np.atleast_2d(points_w)
        out = np.zeros(p.shape[0], bool)
        d = p - origin_w
        oc = self.center_w - origin_w
        # Reject rays that miss the bounding sphere.
        dd = np.einsum("ki,ki->k", d, d)
        s = np.clip(d @ oc / np.maximum(dd, _EPS), 0.0, 1.0)
        miss = d * s[:, None] - oc
        near = np.einsum("ki,ki->k", miss, miss) <= self.bounding_radius**2
        if not near.any():
            return out
        t_in = self._entry(-oc @ self.rot_wl, d[near] @ self.rot_wl)
        out[near] = t_in < 1.0 - 1e-7
        return out

    def _entry(self, o: np.ndarray, d: np.ndarray) -> np.ndarray:
        """Entry parameter of rays o + t d (local frame) for t >= 0, or inf when they miss."""
        with np.errstate(divide="ignore", invalid="ignore"):
            if self.kind == "sphere":
                lo, hi = _quadratic(o[None, :], d, self.half[0])
            else:
                dirs = np.where(np.abs(d) < 1e-300, 1e-300, d)
                t1, t2 = (-self.half - o) / dirs, (self.half - o) / dirs
                slab_lo, slab_hi = np.minimum(t1, t2), np.maximum(t1, t2)
                if self.kind == "box":
                    lo, hi = slab_lo.max(axis=1), slab_hi.min(axis=1)
                else:
                    c_lo, c_hi = _quadratic(o[None, 1:], d[:, 1:], self.half[1])
                    lo, hi = np.maximum(slab_lo[:, 0], c_lo), np.minimum(slab_hi[:, 0], c_hi)
        return np.where((hi >= lo) & (hi >= 0), np.maximum(lo, 0.0), np.inf)

    def skeleton(self) -> np.ndarray:
        """World points whose convex hull is the solid; used for drawing."""
        if self.kind == "box":
            local = np.array([[x, y, z] for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)]) * self.half
        else:
            a = np.linspace(0, 2 * np.pi, 24, endpoint=False)
            if self.kind == "sphere":
                e = np.linspace(-np.pi / 2, np.pi / 2, 13)[:, None]
                local = self.half[0] * np.stack([np.cos(e) * np.cos(a), np.cos(e) * np.sin(a), np.sin(e) + 0 * a],
                                                axis=-1).reshape(-1, 3)
            else:
                ring = np.stack([np.ones_like(a), np.cos(a), np.sin(a)], axis=1) * self.half
                local = np.concatenate([ring, ring * [-1, 1, 1]])
        return self.center_w + local @ self.rot_wl.T

    def mesh(self) -> tuple[np.ndarray, list[tuple[int, ...]]]:
        """World vertices (V, 3) and flat outward faces, counterclockwise seen from outside."""
        if self.kind == "box":
            local = np.array([[x, y, z] for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)], float) * self.half
            faces = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
        elif self.kind == "sphere":
            n, rows = 20, 11
            e = np.linspace(-np.pi / 2, np.pi / 2, rows)[1:-1, None]
            a = np.linspace(0, 2 * np.pi, n, endpoint=False)
            ring = np.stack([np.cos(e) * np.cos(a), np.cos(e) * np.sin(a), np.sin(e) + 0 * a], axis=-1).reshape(-1, 3)
            local = self.half[0] * np.concatenate([ring, [[0, 0, -1], [0, 0, 1]]])
            low, high, last = n * (rows - 2), n * (rows - 2) + 1, n * (rows - 3)
            faces = [(k * n + i, k * n + (i + 1) % n, (k + 1) * n + (i + 1) % n, (k + 1) * n + i)
                     for k in range(rows - 3) for i in range(n)]
            faces += [(low, (i + 1) % n, i) for i in range(n)] + [(high, last + i, last + (i + 1) % n) for i in range(n)]
        else:
            n = 24
            a = np.linspace(0, 2 * np.pi, n, endpoint=False)
            ring = np.stack([np.ones(n), np.cos(a), np.sin(a)], axis=1) * self.half
            local = np.concatenate([ring, ring * [-1, 1, 1]])
            faces = [tuple(range(n)), tuple(range(2 * n - 1, n - 1, -1))]
            faces += [(i, n + i, n + (i + 1) % n, (i + 1) % n) for i in range(n)]
        return self.center_w + local @ self.rot_wl.T, faces

    def lit_surface(self, origin_w: np.ndarray, count: int, rng: np.random.Generator) -> tuple[np.ndarray, np.ndarray]:
        """Random points on the surface that faces ``origin_w`` and the cosine of incidence at each."""
        o = (origin_w - self.center_w) @ self.rot_wl
        pts, nrm = [], []
        need = count
        while need > 0:
            p, n = self._surface(4 * count, rng)
            v = o - p
            cosi = np.einsum("ki,ki->k", v, n) / np.linalg.norm(v, axis=1)
            lit = np.flatnonzero(cosi > 0)[:need]
            pts.append(p[lit])
            nrm.append(cosi[lit])
            need -= lit.size
        return self.center_w + np.concatenate(pts) @ self.rot_wl.T, np.concatenate(nrm)

    def _surface(self, n: int, rng: np.random.Generator) -> tuple[np.ndarray, np.ndarray]:
        if self.kind == "sphere":
            v = rng.normal(size=(n, 3))
            v /= np.linalg.norm(v, axis=1, keepdims=True)
            return v * self.half[0], v
        if self.kind == "box":
            hx, hy, hz = self.half
            area = np.array([hy * hz, hx * hz, hx * hy])
            axis = rng.choice(3, size=n, p=area / area.sum())
            sign = rng.choice([-1.0, 1.0], size=n)
            p = rng.uniform(-1, 1, (n, 3)) * self.half
            nv = np.zeros((n, 3))
            p[np.arange(n), axis] = sign * self.half[axis]
            nv[np.arange(n), axis] = sign
            return p, nv
        hl, rad, _ = self.half
        side = rng.uniform(size=n) < 2 * hl / (2 * hl + rad)     # side area against both caps
        ang = rng.uniform(0, 2 * np.pi, n)
        r = np.where(side, rad, rad * np.sqrt(rng.uniform(size=n)))
        sign = rng.choice([-1.0, 1.0], size=n)
        p = np.stack([np.where(side, rng.uniform(-hl, hl, n), sign * hl), r * np.cos(ang), r * np.sin(ang)], 1)
        nv = np.stack([np.where(side, 0, sign), np.where(side, np.cos(ang), 0), np.where(side, np.sin(ang), 0)], 1)
        return p, nv


def _quadratic(o: np.ndarray, d: np.ndarray, radius: float) -> tuple[np.ndarray, np.ndarray]:
    a = np.maximum(np.einsum("ki,ki->k", d, d), 1e-300)
    b = np.einsum("ki,ki->k", np.broadcast_to(o, d.shape), d)
    c = np.einsum("ki,ki->k", o, o) - radius**2
    disc = b * b - a * c
    root = np.sqrt(np.maximum(disc, 0))
    lo, hi = (-b - root) / a, (-b + root) / a
    return np.where(disc < 0, np.inf, lo), np.where(disc < 0, -np.inf, hi)


def shadow_outline(blocker: Blocker, origin_w: np.ndarray, seafloor_z: float, max_range_m: float,
                   rays: int = 61) -> np.ndarray:
    """Outline (N, 2) of the seafloor shadow in world north, east. Empty if there is none.

    Uses the same ray test as the simulation, so the drawn shadow is the simulated one.
    """
    oc = blocker.center_w - origin_w
    ground = float(np.hypot(oc[0], oc[1]))
    rad = blocker.bounding_radius
    altitude = seafloor_z - origin_w[2]
    if altitude <= 0:
        return np.empty((0, 2))
    g_max = np.sqrt(max(max_range_m**2 - altitude**2, 0.0))
    if g_max <= 0:
        return np.empty((0, 2))
    az0 = np.arctan2(oc[1], oc[0])
    span = np.arcsin(min(rad / ground, 1.0)) if ground > rad else np.pi
    near, far = [], []
    g = np.linspace(max(ground - 1.05 * rad, 1e-3), g_max, 4000)
    for az in np.linspace(az0 - span, az0 + span, rays):
        pts = np.stack([origin_w[0] + g * np.cos(az), origin_w[1] + g * np.sin(az), np.full_like(g, seafloor_z)], 1)
        hit = np.flatnonzero(blocker.blocks(origin_w, pts))
        if hit.size:
            near.append(pts[hit[0], :2])
            far.append(pts[hit[-1], :2])
    return np.array(near + far[::-1]) if near else np.empty((0, 2))
