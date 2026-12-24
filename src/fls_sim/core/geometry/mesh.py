"""Triangle meshes of targets: cleaning, orientation, size, and a light version for drawing.

Local axes of a finished mesh: x = forward, y = starboard, z = down, origin in the middle of the bounding box.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import cached_property, lru_cache
from pathlib import Path

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components

from ..config.library import LIBRARY
from ..config.models import TargetConfig
from .model_files import MeshError, RawModel, read_model
from .rays import TriangleTree

MODELS = Path(__file__).parent / "models"
DRAWN_FACES = 1500


@dataclass(frozen=True, eq=False)
class TriMesh:
    vertices: np.ndarray      # (V, 3) m
    faces: np.ndarray         # (F, 3), counterclockwise seen from outside
    weights: np.ndarray       # (F,) echo power per area, relative
    solid: np.ndarray         # (F,) True where the face belongs to a closed surface

    @cached_property
    def _cross(self) -> np.ndarray:
        return _cross(self.vertices, self.faces)

    @cached_property
    def areas(self) -> np.ndarray:
        return np.linalg.norm(self._cross, axis=1) / 2

    @cached_property
    def normals(self) -> np.ndarray:
        return self._cross / (2 * self.areas[:, None])

    @cached_property
    def half(self) -> np.ndarray:
        """Half extents along the local axes."""
        return np.ptp(self.vertices, axis=0) / 2

    @cached_property
    def radius(self) -> float:
        return float(np.linalg.norm(self.vertices, axis=1).max())

    @cached_property
    def tree(self) -> TriangleTree:
        return TriangleTree(self.vertices[self.faces])

    @cached_property
    def drawing(self) -> tuple[np.ndarray, np.ndarray]:
        """Vertices and at most ``DRAWN_FACES`` faces for the 3D view. Open surfaces are included from both sides."""
        v, f, solid = self.vertices, self.faces, self.solid
        cells = 96.0
        while len(f) > DRAWN_FACES:
            # Merge the vertices inside every cell of a grid and drop the triangles that collapse.
            size = 2 * self.half.max() / cells
            _, near = np.unique(np.floor(self.vertices / size).astype(np.int64), axis=0, return_inverse=True)
            near = near.reshape(-1)
            count = np.bincount(near)
            v = np.stack([np.bincount(near, self.vertices[:, k]) / count for k in range(3)], 1)
            f = near[self.faces]
            keep = (f[:, 0] != f[:, 1]) & (f[:, 1] != f[:, 2]) & (f[:, 2] != f[:, 0])
            _, first = np.unique(np.sort(f[keep], axis=1), axis=0, return_index=True)
            keep = np.flatnonzero(keep)[np.sort(first)]
            f, solid = f[keep], self.solid[keep]
            cells *= 0.85
        return v, np.concatenate([f, f[~solid][:, ::-1]])


def _cross(v: np.ndarray, f: np.ndarray) -> np.ndarray:
    return np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]])


def clean(vertices: np.ndarray, faces: np.ndarray, weights: np.ndarray | None = None) -> TriMesh:
    """Merge equal vertices, drop faces without area and turn all faces of every closed part outward."""
    v, f = np.asarray(vertices, float), np.asarray(faces, np.int64)
    w = np.ones(len(f)) if weights is None else np.asarray(weights, float)
    used, f = np.unique(f, return_inverse=True)
    v, f = v[used], f.reshape(-1, 3)
    size = float(np.ptp(v, axis=0).max()) if len(v) else 0.0
    if size <= 0:
        raise MeshError("the model has no surface")
    _, first, same = np.unique(np.round((v - v.min(0)) / (1e-7 * size)), axis=0, return_index=True, return_inverse=True)
    v, f = v[first], same.reshape(-1)[f]
    keep = np.linalg.norm(_cross(v, f), axis=1) > 1e-14 * size**2
    f, w = f[keep], w[keep]
    if len(f) == 0:
        raise MeshError("the model has no surface")
    f, solid = _orient(v, f)
    return TriMesh(v, f, w, solid)


def _orient(v: np.ndarray, f: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Faces with consistent outward winding, and which of them belong to a closed part."""
    n = len(f)
    a, b = f[:, [0, 1, 2]].T.ravel(), f[:, [1, 2, 0]].T.ravel()
    face, forward = np.tile(np.arange(n), 3), a < b
    _, edge, count = np.unique(np.minimum(a, b) * len(v) + np.maximum(a, b), return_inverse=True, return_counts=True)
    edge = edge.reshape(-1)
    order = np.argsort(edge, kind="stable")
    pair = order[count[edge[order]] == 2].reshape(-1, 2)          # half-edges of the two faces that share an edge
    one, two = face[pair].T
    agree = forward[pair[:, 0]] != forward[pair[:, 1]]            # neighbors with equal winding cross in opposite directions
    # Every face appears twice, as it is and turned over. Links join the versions that fit together, so the two
    # versions of a part end up in two components, and either one is wound consistently.
    row = np.concatenate([one, one + n])
    col = np.concatenate([np.where(agree, two, two + n), np.where(agree, two + n, two)])
    _, label = connected_components(coo_matrix((np.ones(row.size), (row, col)), (2 * n, 2 * n)), directed=False)
    turn = label[:n] > label[n:]
    f = np.where(turn[:, None], f[:, ::-1], f)
    part = np.minimum(label[:n], label[n:])
    loose = (label[:n] == label[n:]) | (count[edge].reshape(3, n) != 2).any(0)       # one-sided, or an open edge
    solid = np.bincount(part, loose)[part] == 0
    middle = v[f].mean(1)
    share = np.bincount(part)
    center = np.stack([np.bincount(part, middle[:, k]) / np.maximum(share, 1) for k in range(3)], 1)
    volume = np.bincount(part, np.einsum("ki,ki->k", middle - center[part], _cross(v, f)))
    return np.where(volume[part, None] < 0, f[:, ::-1], f), solid


_AXES = {f"{s}{a}": q * np.eye(3)[k] for k, a in enumerate("xyz") for s, q in (("", 1.0), ("-", -1.0))}


def _place(raw: RawModel, forward: str, up: str, weights: dict[str, float]) -> TriMesh:
    """Mesh in local axes, centered, in the units of the file."""
    ahead, top = _AXES[forward], _AXES[up]
    v = raw.vertices @ np.stack([ahead, np.cross(ahead, top), -top], 1)
    share = np.array([weights.get(g, 1.0) for g in raw.groups])
    mesh = clean(v, raw.faces, share[raw.group] if raw.group is not None else None)
    v = mesh.vertices
    return TriMesh(v - (v.min(0) + v.max(0)) / 2, mesh.faces, mesh.weights, mesh.solid)


@lru_cache(maxsize=16)
def _model(path: Path, stamp: tuple[int, int], forward: str, up: str, key: str | None) -> TriMesh:
    return _place(read_model(path), forward, up, LIBRARY[key].weights if key else {})


@lru_cache(maxsize=16)
def _sized(path: Path, stamp: tuple[int, int], forward: str, up: str, key: str | None,
           scale: tuple[float, ...] | None, length: float | None) -> TriMesh:
    """``scale`` holds one factor or the three wanted dimensions; ``length`` scales evenly to a length."""
    mesh = _model(path, stamp, forward, up, key)
    size = 2 * mesh.half
    if length is not None:
        if size[0] <= 0:
            raise MeshError("the model has no length along its forward axis")
        factor = np.full(3, length / size[0])
    elif len(scale) == 3:
        factor = np.array(scale) / np.where(size > 0, size, np.array(scale))      # a flat model stays flat
    else:
        factor = np.full(3, scale[0])
    return TriMesh(mesh.vertices * factor, mesh.faces, mesh.weights, mesh.solid)


def _stamp(path: Path) -> tuple[int, int]:
    """Changes when the file changes, so that an edited model is read again."""
    try:
        s = path.stat()
    except OSError as exc:
        raise MeshError(f"cannot read {path}: {exc.strerror or exc}") from exc
    return s.st_mtime_ns, s.st_size


def model_path(t: TargetConfig) -> Path:
    return MODELS / LIBRARY[t.shape].model if t.shape in LIBRARY else Path(t.mesh_file)


def load_mesh(t: TargetConfig) -> TriMesh:
    """Mesh of a built-in target or a model file at the configured size. Results are cached."""
    path = model_path(t)
    if t.shape in LIBRARY:
        return _sized(path, _stamp(path), "x", "z", t.shape, t.dimensions_m, None)
    scale = t.dimensions_m if t.mesh_fit == "dimensions" else (t.mesh_scale,)
    return _sized(path, _stamp(path), t.mesh_forward, t.mesh_up, None, scale,
                  t.dimensions_m[0] if t.mesh_fit == "length" else None)


@dataclass(frozen=True)
class ModelInfo:
    """What a model file holds, before it is placed in a scene."""

    size: tuple[float, float, float]      # length, width, height in units of the file
    triangles: int
    closed: bool


def inspect_model(path: str | Path, forward: str = "x", up: str = "z") -> ModelInfo:
    """Read a model file and describe it. Raises :class:`MeshError` with a reason if it cannot be used."""
    path = Path(path)
    mesh = _model(path, _stamp(path), forward, up, None)
    return ModelInfo(tuple(float(q) for q in 2 * mesh.half), len(mesh.faces), bool(mesh.solid.all()))
