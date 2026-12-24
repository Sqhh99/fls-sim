"""Readers for .obj and .stl models.

The files come from anywhere, so sizes, indices and numbers are checked before they are used.
"""

from __future__ import annotations

import struct
from dataclasses import dataclass
from pathlib import Path

import numpy as np

MAX_BYTES = 256 * 2**20
MAX_TRIANGLES = 1_000_000
MAX_CORNERS = 500       # of one polygon that is not convex


class MeshError(ValueError):
    """A model file cannot be read or holds no usable surface."""


@dataclass(frozen=True, eq=False)
class RawModel:
    """Triangles in the axes and units of the file."""

    vertices: np.ndarray              # (V, 3)
    faces: np.ndarray                 # (F, 3)
    groups: tuple[str, ...] = ("",)
    group: np.ndarray | None = None   # (F,) index into groups


def read_model(path: str | Path) -> RawModel:
    path = Path(path)
    reader = {".obj": _read_obj, ".stl": _read_stl}.get(path.suffix.lower())
    if reader is None:
        raise MeshError(f"{path.name}: only .obj and .stl models can be read")
    try:
        if path.stat().st_size > MAX_BYTES:
            raise MeshError(f"{path.name}: the file is larger than {MAX_BYTES // 2**20} MB")
        data = path.read_bytes()
    except OSError as exc:
        raise MeshError(f"cannot read {path}: {exc.strerror or exc}") from exc
    raw = reader(data, path.name)
    if len(raw.faces) == 0:
        raise MeshError(f"{path.name}: the file holds no faces")
    if len(raw.faces) > MAX_TRIANGLES:
        raise MeshError(f"{path.name}: more than {MAX_TRIANGLES} triangles")
    if not np.isfinite(raw.vertices[raw.faces]).all():
        raise MeshError(f"{path.name}: a coordinate is not a finite number")
    return raw


def _read_obj(data: bytes, name: str) -> RawModel:
    vertices, faces, group, groups, current = [], [], [], {"": 0}, 0
    text = data.decode("utf-8", errors="replace").replace("\\\r\n", " ").replace("\\\n", " ")
    for number, line in enumerate(text.splitlines(), 1):
        key, *rest = line.split("#", 1)[0].split() or [""]
        try:
            if key == "v":
                vertices.append((float(rest[0]), float(rest[1]), float(rest[2])))
            elif key == "f":
                index = [int(q.split("/", 1)[0]) for q in rest]
                index = [i - 1 if i > 0 else len(vertices) + i for i in index]
                if len(index) < 3 or min(index) < 0 or max(index) >= len(vertices):
                    raise ValueError
                split = [index] if len(index) == 3 else _triangulate([vertices[i] for i in index], index)
                faces += split
                group += [current] * len(split)
            elif key in ("g", "o"):
                current = groups.setdefault(" ".join(rest), len(groups))
        except (ValueError, IndexError):
            raise MeshError(f"{name}, line {number}: not a valid vertex or face") from None
        if len(faces) > MAX_TRIANGLES:
            break
    return RawModel(np.array(vertices, float).reshape(-1, 3), np.array(faces, np.int64).reshape(-1, 3), tuple(groups),
                    np.array(group, np.int64))


def _triangulate(corners: list, index: list[int]) -> list[list[int]]:
    """Split a polygon by cutting off ears, which also works for polygons that are not convex."""
    p = np.array(corners)
    normal = np.cross(p - p[0], np.roll(p, -1, 0) - p[0]).sum(0)
    keep = [k for k in range(3) if k != int(np.argmax(np.abs(normal)))]
    sign = np.sign(normal[3 - sum(keep)]) * (-1 if keep == [0, 2] else 1)
    q = (p[:, keep] * [1, sign or 1]).tolist()

    def turn(a, b, c) -> float:
        return (q[b][0] - q[a][0]) * (q[c][1] - q[a][1]) - (q[b][1] - q[a][1]) * (q[c][0] - q[a][0])

    n = len(index)
    if all(turn(k - 1, k, (k + 1) % n) > 0 for k in range(n)):
        return [[index[0], index[k], index[k + 1]] for k in range(1, n - 1)]
    if n > MAX_CORNERS:                                # the search for ears takes too long
        raise ValueError
    left, out = list(range(n)), []
    while len(left) > 3:
        for k in range(len(left)):
            a, b, c = left[k - 1], left[k], left[(k + 1) % len(left)]
            if turn(a, b, c) > 0 and not any(
                    turn(a, b, d) >= 0 and turn(b, c, d) >= 0 and turn(c, a, d) >= 0 for d in left if d not in (a, b, c)):
                break
        else:
            k = 1                                      # flat or crossing itself: any split is as good
            a, b, c = left[0], left[1], left[2]
        out.append([index[a], index[b], index[c]])
        del left[k]
    return [*out, [index[i] for i in left]]


def _read_stl(data: bytes, name: str) -> RawModel:
    count = struct.unpack_from("<I", data, 80)[0] if len(data) >= 84 else -1
    if count >= 0 and len(data) >= 84 + 50 * count and not (count == 0 and data.lstrip()[:5] == b"solid"):
        if count > MAX_TRIANGLES:
            raise MeshError(f"{name}: more than {MAX_TRIANGLES} triangles")
        record = np.dtype([("normal", "<f4", 3), ("corner", "<f4", (3, 3)), ("extra", "<u2")])
        corners = np.frombuffer(data, record, count, 84)["corner"].astype(float).reshape(-1, 3)
    elif data.lstrip()[:5].lower() == b"solid":
        words = data.split()
        at = [i for i, w in enumerate(words) if w.lower() == b"vertex"]
        try:
            corners = np.array([[float(q) for q in words[i + 1:i + 4]] for i in at], float).reshape(-1, 3)
        except ValueError:
            raise MeshError(f"{name}: a vertex is not three numbers") from None
        if len(corners) % 3:
            raise MeshError(f"{name}: the file ends inside a triangle")
    else:
        raise MeshError(f"{name}: not an STL file, or cut short")
    return RawModel(corners, np.arange(len(corners)).reshape(-1, 3))
