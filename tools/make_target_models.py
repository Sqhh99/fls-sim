"""Build the models of the built-in targets in src/fls_sim/core/geometry/models.

    python tools/make_target_models.py

The shapes are made of lofted tubes and boxes, all closed, in x forward, y port, z up. Parts may run into each other;
the ray tests only see the outside. Every model is scaled to the dimensions in the catalog.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np

from fls_sim.core.config.library import LIBRARY
from fls_sim.core.geometry.mesh import MODELS, clean

Part = tuple[str, np.ndarray, np.ndarray]      # group, vertices, triangles


def loft(rings, group="body", regions=None) -> list[Part]:
    """Closed skin over rings (R, N, 3) of points. ``regions(center)`` can name the group of single triangles."""
    p = np.asarray(rings, float)
    r, n, _ = p.shape
    v = np.concatenate([p.reshape(-1, 3), p[[0, -1]].mean(1)])
    i, j = np.arange((r - 1) * n), np.roll(np.arange(r * n).reshape(r, n), -1, 1).ravel()
    faces = [np.stack([i, i + n, j[i + n]], 1), np.stack([i, j[i + n], j[i]], 1)]
    ends = np.arange(n), (r - 1) * n + np.arange(n)
    faces += [np.stack([np.full(n, r * n), ends[0], j[ends[0]]], 1), np.stack([np.full(n, r * n + 1), j[ends[1]], ends[1]], 1)]
    f = np.concatenate(faces)
    if regions is None:
        return [(group, v, f)]
    names = np.array([regions(c) or group for c in v[f].mean(1)])
    return [(g, v, f[names == g]) for g in dict.fromkeys(names)]


def oval(x, half_width, half_height, z=0.0, n=20, power=1.0) -> np.ndarray:
    """Ring across the x axis. A power below 1 makes the corners fuller."""
    a = np.linspace(0, 2 * np.pi, n, endpoint=False)
    c, s = np.cos(a), np.sin(a)
    return np.stack([np.full(n, x), half_width * np.sign(c) * np.abs(c) ** power, z + half_height * np.sign(s) * np.abs(s) ** power], 1)


def tube(points, radii, group="body", n=10) -> list[Part]:
    """Round limb along a line of points."""
    p, rings = np.asarray(points, float), []
    way = np.gradient(p, axis=0)
    for at, r, d in zip(p, radii, way / np.linalg.norm(way, axis=1, keepdims=True)):
        side = np.cross(d, [0, 0, 1.0]) if abs(d[2]) < 0.9 else np.cross(d, [1.0, 0, 0])
        side /= np.linalg.norm(side)
        a = np.linspace(0, 2 * np.pi, n, endpoint=False)[:, None]
        rings.append(at + r * (np.cos(a) * side + np.sin(a) * np.cross(side, d)))
    return loft(rings, group)


def rounded(a, b, radius, group="body", n=12, steps=4) -> list[Part]:
    """Capsule from a to b, including the round ends."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    d = (b - a) / np.linalg.norm(b - a)
    e = np.linspace(0.12, np.pi / 2, steps)
    pts = [a + d * radius * (1 - np.cos(q)) for q in e] + [b - d * radius * (1 - np.cos(q)) for q in e[::-1]]
    return tube(pts, [*(radius * np.sin(e)), *(radius * np.sin(e[::-1]))], group, n)


def plate(outline, thickness, group="body", *, flat=False) -> list[Part]:
    """Thin fin with a star-shaped outline of (x, z) points, or (x, y) if it lies flat."""
    q = np.asarray(outline, float)
    zero = np.zeros(len(q))
    lay = (lambda t: np.stack([q[:, 0], q[:, 1], zero + t], 1)) if flat else (lambda t: np.stack([q[:, 0], zero + t, q[:, 1]], 1))
    return loft([lay(-thickness / 2), lay(thickness / 2)], group)


def box(center, size, group, top=1.0) -> list[Part]:
    """Box whose upper face is scaled by ``top``."""
    (cx, cy, cz), (sx, sy, sz) = center, size
    corners = np.array([[1, 1], [-1, 1], [-1, -1], [1, -1]]) / 2
    ring = lambda z, k: np.stack([cx + corners[:, 0] * sx * k, cy + corners[:, 1] * sy * k, np.full(4, z)], 1)  # noqa: E731
    return loft([ring(cz - sz / 2, 1.0), ring(cz + sz / 2, top)], group)


def move(parts: list[Part], offset=(0, 0, 0), pitch=0.0, roll=0.0) -> list[Part]:
    cp, sp, cr, sr = np.cos(pitch), np.sin(pitch), np.cos(roll), np.sin(roll)
    rot = np.array([[cp, 0, -sp], [0, 1, 0], [sp, 0, cp]]) @ np.array([[1, 0, 0], [0, cr, -sr], [0, sr, cr]])
    return [(g, v @ rot.T + offset, f) for g, v, f in parts]


def fish() -> list[Part]:
    s = np.linspace(0, 1, 24) ** 1.4                          # snout to tail root
    x = 0.30 - 0.50 * s
    grow = np.sin(np.pi * np.clip(s, 0.0015, 1) ** 0.62) ** 0.75
    height = 0.078 * grow * (1 - 0.15 * s) + 0.013 * s
    width = 0.048 * grow * (1 - 0.35 * s) + 0.005 * s
    skin = loft([oval(a, w, h) for a, w, h in zip(x, width, height)], "body",
                lambda c: "swim_bladder" if -0.03 < c[0] < 0.14 and -0.02 < c[2] < 0.045 else None)
    tail = plate([(-0.185, 0.0), (-0.215, 0.035), (-0.30, 0.095), (-0.285, 0.05), (-0.262, 0.0), (-0.285, -0.05), (-0.30, -0.095),
                  (-0.215, -0.035)], 0.006, "fins")
    back = plate([(0.10, 0.06), (0.06, 0.105), (-0.02, 0.09), (-0.09, 0.05), (0.0, 0.05)], 0.005, "fins")
    belly = plate([(-0.06, -0.045), (-0.085, -0.09), (-0.125, -0.065), (-0.12, -0.03)], 0.005, "fins")
    flipper = plate([(0.13, 0.0), (0.105, 0.03), (0.05, 0.055), (0.06, 0.02), (0.08, 0.0)], 0.004, "fins", flat=True)
    mirror = [(g, v * [1, -1, 1], f) for g, v, f in flipper]
    return [*skin, *tail, *back, *belly, *move(flipper, (0, 0.03, -0.03), roll=-0.5), *move(mirror, (0, -0.03, -0.03), roll=0.5)]


def ship() -> list[Part]:
    rings = []
    for x in np.concatenate([np.linspace(-6, 2, 9), np.linspace(2.7, 5.9, 9)]):
        t = np.clip((x - 1.0) / 5.0, 0, 1)                    # 0 amidships, 1 at the stem
        beam = 1.8 * (1 - t**2.4) ** 0.9 * (1 - 0.12 * np.clip((-x - 3) / 3, 0, 1)) + 0.03
        deck, keel = 1.0 + 0.55 * t**2, -1.0 + 0.9 * t**3 + 0.25 * np.clip((-x - 4) / 2, 0, 1)
        bilge = beam * (0.80 - 0.5 * t)
        half = [(beam, deck), (beam * (1 - 0.06 * t), deck * 0.35), (0.96 * beam * (1 - 0.25 * t), -0.25), (bilge, keel + 0.45),
                (0.55 * bilge, keel + 0.12), (0.06, keel)]
        ring = [*half, *[(-y, z) for y, z in half[::-1]]]
        rake = 0.35 * t**2                                    # the stem leans forward above the water
        rings.append([(x + rake * (z - keel) / (deck - keel), y, z) for y, z in ring])
    house = box((-1.6, 0, 1.55), (4.4, 2.5, 1.4), "deckhouse", 0.94)
    bridge = box((-0.5, 0, 2.65), (1.8, 2.1, 1.0), "deckhouse", 0.88)
    funnel = tube([(-2.9, 0, 2.0), (-2.95, 0, 2.6), (-3.0, 0, 3.0)], [0.32, 0.30, 0.28], "deckhouse", 12)
    mast = tube([(-0.6, 0, 3.0), (-0.65, 0, 3.4), (-0.7, 0, 3.9)], [0.07, 0.06, 0.04], "mast", 8)
    return [*loft(rings, "hull"), *house, *bridge, *funnel, *mast]


def diver() -> list[Part]:
    parts = loft([oval(x, w, h, z, 18, 0.85) for x, w, h, z in (
        (0.80, 0.05, 0.05, 0.02), (0.76, 0.13, 0.08, 0.01), (0.68, 0.20, 0.11, 0.0), (0.52, 0.20, 0.125, 0.0), (0.34, 0.165, 0.11, 0.0),
        (0.20, 0.165, 0.11, 0.0), (0.10, 0.14, 0.09, 0.0), (0.05, 0.06, 0.04, 0.0))], "body")
    parts += rounded((0.76, 0, 0.03), (1.04, 0, 0.05), 0.105, "body")                       # head in a hood
    parts += rounded((0.18, 0, 0.215), (0.80, 0, 0.215), 0.088, "tank", 14)
    for side, kick in ((1, 0.09), (-1, -0.09)):
        hip, knee, foot = np.array([0.14, 0.09 * side, 0]), np.array([-0.30, 0.12 * side, 0.3 * kick]), np.array([-0.72, 0.13 * side, kick])
        parts += tube([hip + [0.06, 0, 0], hip, (hip + knee) / 2, knee, (knee + foot) / 2, foot, foot - [0.05, 0, 0]],
                      [0.05, 0.088, 0.08, 0.06, 0.055, 0.042, 0.03], "body")
        blade = plate([(0.03, 0.045), (-0.10, 0.075), (-0.42, 0.10), (-0.44, 0.0), (-0.42, -0.10), (-0.10, -0.075), (0.03, -0.045)],
                      0.014, "fins", flat=True)
        parts += move(blade, foot, pitch=0.6 * np.sign(kick) * -0.4)
        shoulder, elbow, hand = np.array([0.68, 0.19 * side, -0.01]), np.array([0.46, 0.30 * side, -0.09]), np.array([0.66, 0.25 * side, -0.20])
        parts += tube([shoulder + [0.05, -0.04 * side, 0], shoulder, elbow, (elbow + hand) / 2, hand, hand + [0.06, 0, -0.01]],
                      [0.035, 0.058, 0.046, 0.042, 0.036, 0.022], "body")
    return parts


def write(path: Path, parts: list[Part], dimensions) -> int:
    """Scale to length, width and height, check that everything is closed, and write an .obj file."""
    v = np.concatenate([p[1] for p in parts])
    low, high = v.min(0), v.max(0)
    names, lines, total = list(dict.fromkeys(p[0] for p in parts)), [], 0
    corners, faces, group, start = [], [], [], 0
    for g, q, f in parts:
        corners.append((q - (low + high) / 2) / (high - low) * dimensions)
        faces.append(f + start)
        group += [names.index(g)] * len(f)
        start += len(q)
    mesh = clean(np.round(np.concatenate(corners), 5), np.concatenate(faces), np.array(group, float))
    assert mesh.solid.all(), f"{path.name} is not closed"
    lines += [f"# {path.stem}: built-in target of fls-sim, made by tools/make_target_models.py. GPL-3.0, like the program.",
              "# x forward, y port, z up, meters"]
    lines += ["v " + " ".join(f"{c + 0.0:.5f}" for c in p) for p in mesh.vertices]
    for k, g in enumerate(names):
        lines += [f"g {g}", *("f " + " ".join(str(i + 1) for i in f) for f in mesh.faces[mesh.weights == k])]
        total += int(np.sum(mesh.weights == k))
    path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    return total


if __name__ == "__main__":
    for key, build in (("fish", fish), ("ship", ship), ("diver", diver)):
        item = LIBRARY[key]
        print(f"{item.model}: {write(MODELS / item.model, build(), np.array(item.dimensions_m))} triangles")
