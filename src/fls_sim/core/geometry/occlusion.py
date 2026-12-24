"""Solids that block sound: closed-form spheres, boxes and cylinders, and triangle meshes.

All of them answer the same questions, so the scene, the preview and the exports never ask what a target is made of.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass

import numpy as np
from scipy.spatial import ConvexHull, QhullError

from ..config.library import LIBRARY
from ..config.models import TargetConfig
from .frames import rotation_rpy
from .mesh import TriMesh, load_mesh, model_path
from .model_files import MeshError
from .outline import largest_first, silhouette, trace

_EPS = 1e-9
_END = 1e-7        # a surface does not block the points on it
_ROUNDS = 100      # of drawing highlights, for models that show the projector almost nothing


@dataclass(frozen=True)
class Blocker:
    """Solid at a place in the world. Local axes: x = length axis, y = width, z = down."""

    target_id: str
    kind: str                 # the shape of the target
    center_w: np.ndarray      # (3,)
    rot_wl: np.ndarray        # (3, 3) local -> world
    half: np.ndarray          # (3,) half extents; cylinder: (half length, radius, radius); sphere: radius in all

    @staticmethod
    def from_target(t: TargetConfig, center_w=None) -> "Blocker | None":
        """Solid of a target, or None for a point. ``center_w`` replaces the configured position."""
        if t.shape == "point":
            return None
        l, w, h = t.dimensions_m
        rot = rotation_rpy(t.roll_deg, t.pitch_deg, t.heading_deg)
        center = np.asarray(t.position_ned_m if center_w is None else center_w, float)
        if t.shape == "mesh" or t.shape in LIBRARY:
            try:
                mesh = load_mesh(t)
            except MeshError as exc:
                raise MeshError(f"target {t.id}: {exc}") from exc
            if t.shape == "mesh" and t.mesh_pivot == "bottom":
                center = center - rot[:, 2] * mesh.half[2]
            return MeshBlocker(t.id, t.shape, center, rot, mesh.half, mesh,
                               model_path(t).name)
        if t.shape == "sphere":
            half = np.array([l / 2] * 3)
        elif t.shape == "box":
            half = np.array([l / 2, w / 2, h / 2])
        else:
            half = np.array([l / 2, w / 2, w / 2])
            if t.cylinder_axis == "vertical":
                rot = rot @ rotation_rpy(0.0, 90.0, 0.0)
        return Primitive(t.id, t.shape, center, rot, half)

    @property
    def bounding_radius(self) -> float:
        raise NotImplementedError

    @property
    def model(self) -> dict | None:
        """Where the shape comes from, for the exported ground truth. None for simple solids."""
        return None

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
        if near.any():
            out[near] = self._hits(-oc @ self.rot_wl, d[near] @ self.rot_wl)
        return out

    def _hits(self, o: np.ndarray, d: np.ndarray) -> np.ndarray:
        """True where the segment o to o + d (local frame) enters the solid before its end."""
        raise NotImplementedError

    def lit_surface(self, origin_w: np.ndarray, count: int, rng: np.random.Generator) -> tuple[np.ndarray, np.ndarray]:
        """Random points, uniform over the surface seen from ``origin_w``, and the echo amplitude at each.

        The amplitude is the cosine of incidence, times the root of the echo weight where the surface has one.
        """
        raise NotImplementedError

    def silhouettes(self, project: Callable[[np.ndarray], np.ndarray]) -> list[np.ndarray]:
        """Outline (N, 2) of the solid in a drawing plane, as closed loops. ``project`` maps world points to the plane."""
        raise NotImplementedError

    def mesh(self) -> tuple[np.ndarray, Sequence]:
        """World vertices (V, 3) and flat outward faces for drawing, counterclockwise seen from outside."""
        raise NotImplementedError

    def shadow_columns(self, origin_w: np.ndarray, rays: int) -> np.ndarray:
        """Azimuths, relative to the direction of the center, that cover the shadow."""
        oc = self.center_w - origin_w
        ground = float(np.hypot(oc[0], oc[1]))
        rad = self.bounding_radius
        span = np.arcsin(min(rad / ground, 1.0)) if ground > rad else np.pi
        return np.linspace(-span, span, rays)


@dataclass(frozen=True)
class Primitive(Blocker):
    """Convex solid with a closed-form ray test."""

    @property
    def bounding_radius(self) -> float:
        return float(self.half[0] if self.kind == "sphere" else np.linalg.norm(self.half))

    def _hits(self, o: np.ndarray, d: np.ndarray) -> np.ndarray:
        return self._entry(o, d) < 1.0 - _END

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

    def silhouettes(self, project: Callable[[np.ndarray], np.ndarray]) -> list[np.ndarray]:
        points = project(self.skeleton())
        try:
            return [points[ConvexHull(points).vertices]]
        except (QhullError, ValueError):
            return [points]

    def mesh(self) -> tuple[np.ndarray, Sequence]:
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


@dataclass(frozen=True)
class MeshBlocker(Blocker):
    """Triangle mesh, which may have hollows, holes and separate parts."""

    surface: TriMesh
    file: str

    @property
    def model(self) -> dict:
        return {"file": self.file, "triangles": len(self.surface.faces), "closed": bool(self.surface.solid.all())}

    @property
    def bounding_radius(self) -> float:
        return self.surface.radius

    def _hits(self, o: np.ndarray, d: np.ndarray) -> np.ndarray:
        return self.surface.tree.blocked(o, d, 1.0 - _END)

    def lit_surface(self, origin_w: np.ndarray, count: int, rng: np.random.Generator) -> tuple[np.ndarray, np.ndarray]:
        """Unlike a convex solid, a mesh can hide parts of itself. Those parts get no points."""
        o, m = (origin_w - self.center_w) @ self.rot_wl, self.surface
        toward = np.einsum("ki,ki->k", o - m.vertices[m.faces[:, 0]], m.normals)
        # A closed surface shows only its outside. An open one has no outside, so both faces count.
        area = np.where((toward > 0) | ~m.solid, m.areas, 0.0)
        pts, amp, need = [], [], count
        for _ in range(_ROUNDS if area.any() else 0):
            f = rng.choice(len(area), size=4 * count, p=area / area.sum())
            a, b = rng.random((2, f.size))
            a, b = np.where(a + b > 1, 1 - a, a), np.where(a + b > 1, 1 - b, b)
            v0, v1, v2 = (m.vertices[m.faces[f, k]] for k in range(3))
            p = v0 + a[:, None] * (v1 - v0) + b[:, None] * (v2 - v0)
            ray = p - o
            cosi = np.abs(np.einsum("ki,ki->k", ray, m.normals[f])) / np.maximum(np.linalg.norm(ray, axis=1), _EPS)
            seen = np.flatnonzero((cosi > 0) & ~m.tree.blocked(o, ray, 1.0 - _END))[:need]
            pts.append(p[seen])
            amp.append(cosi[seen] * np.sqrt(m.weights[f[seen]]))
            need -= seen.size
            if need == 0:
                break
        if need == count:
            raise MeshError(f"target {self.target_id}: the projector sees no part of the surface; is it inside the model?")
        return self.center_w + np.concatenate(pts) @ self.rot_wl.T, np.concatenate(amp)

    def _world(self, local: np.ndarray) -> np.ndarray:
        return self.center_w + local @ self.rot_wl.T

    def silhouettes(self, project: Callable[[np.ndarray], np.ndarray]) -> list[np.ndarray]:
        return largest_first(silhouette(project(self._world(self.surface.vertices)), self.surface.faces))

    def mesh(self) -> tuple[np.ndarray, Sequence]:
        vertices, faces = self.surface.drawing
        return self._world(vertices), faces

    def shadow_columns(self, origin_w: np.ndarray, rays: int) -> np.ndarray:
        """Follows the real width of the model, which can be far narrower than its bounding sphere."""
        oc = self.center_w - origin_w
        if np.hypot(oc[0], oc[1]) <= self.bounding_radius:
            return super().shadow_columns(origin_w, 2 * rays - 1)
        v = self._world(self.surface.vertices) - origin_w
        az = np.arctan2(oc[0] * v[:, 1] - oc[1] * v[:, 0], oc[0] * v[:, 0] + oc[1] * v[:, 1])
        lo, hi = float(az.min()), float(az.max())
        margin = 1e-4 * (hi - lo)
        return np.linspace(lo + margin, hi - margin, 2 * rays - 1)


def _quadratic(o: np.ndarray, d: np.ndarray, radius: float) -> tuple[np.ndarray, np.ndarray]:
    a = np.maximum(np.einsum("ki,ki->k", d, d), 1e-300)
    b = np.einsum("ki,ki->k", np.broadcast_to(o, d.shape), d)
    c = np.einsum("ki,ki->k", o, o) - radius**2
    disc = b * b - a * c
    root = np.sqrt(np.maximum(disc, 0))
    lo, hi = (-b - root) / a, (-b + root) / a
    return np.where(disc < 0, np.inf, lo), np.where(disc < 0, -np.inf, hi)


def shadow_loops(blocker: Blocker, origin_w: np.ndarray, seafloor_z: float, max_range_m: float,
                 rays: int = 61) -> list[np.ndarray]:
    """Outline of the seafloor shadow in world north, east as closed loops (N, 2), largest first. Empty if there is none.

    Uses the same ray test as the simulation, so the drawn shadow is the simulated one. A convex solid gives one
    loop. Other bodies can also cast separate parts and leave lit holes: a point is in shadow when an odd number of
    loops surround it.
    """
    oc = blocker.center_w - origin_w
    ground = float(np.hypot(oc[0], oc[1]))
    rad = blocker.bounding_radius
    altitude = seafloor_z - origin_w[2]
    if altitude <= 0:
        return []
    g_max = np.sqrt(max(max_range_m**2 - altitude**2, 0.0))
    if g_max <= 0:
        return []
    az0 = np.arctan2(oc[1], oc[0])
    g = np.linspace(max(ground - 1.05 * rad, 1e-3), g_max, 4000)
    azimuths, columns = az0 + blocker.shadow_columns(origin_w, rays), []
    for az in azimuths:
        pts = np.stack([origin_w[0] + g * np.cos(az), origin_w[1] + g * np.sin(az), np.full_like(g, seafloor_z)], 1)
        edge = np.flatnonzero(np.diff(blocker.blocks(origin_w, pts), prepend=False, append=False))
        columns.append([(g[a], g[b - 1]) for a, b in edge.reshape(-1, 2)])
    loops = [np.array([(origin_w[0] + r * np.cos(azimuths[c]), origin_w[1] + r * np.sin(azimuths[c])) for c, r in loop])
             for loop in trace(columns)]
    return largest_first([q for q in loops if len(q) > 2]) if len(loops) > 1 else loops


def shadow_outline(blocker: Blocker, origin_w: np.ndarray, seafloor_z: float, max_range_m: float,
                   rays: int = 61) -> np.ndarray:
    """Largest loop of the seafloor shadow, (N, 2), which is all of it for a convex solid. Empty if there is none."""
    loops = shadow_loops(blocker, origin_w, seafloor_z, max_range_m, rays)
    return loops[0] if loops else np.empty((0, 2))
