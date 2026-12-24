"""Speed of the ray tests and previews of model targets on this machine.

    python benchmarks/bench_meshes.py
"""

from __future__ import annotations

import platform
import tempfile
import time
from pathlib import Path

import numpy as np

from fls_sim.core.config import SimConfig
from fls_sim.core.geometry.mesh import clean
from fls_sim.core.geometry.rays import _numba
from fls_sim.core.scene.preview import scene_preview


def bumpy(triangles: int) -> tuple[np.ndarray, np.ndarray]:
    """Closed ring with waves, which is not convex and hides parts of itself."""
    m = int(np.sqrt(triangles / 4))
    n = triangles // (2 * m)
    a, b = np.meshgrid(np.arange(n) * 2 * np.pi / n, np.arange(m) * 2 * np.pi / m, indexing="ij")
    r = 0.6 + 0.08 * np.sin(9 * a) * np.cos(3 * b)
    v = np.stack([(2 + r * np.cos(b)) * np.cos(a), (2 + r * np.cos(b)) * np.sin(a), r * np.sin(b)], -1).reshape(-1, 3)
    i = np.arange(n * m).reshape(n, m)
    p, q = np.roll(i, -1, 0), np.roll(i, -1, 1)
    s = np.roll(p, -1, 1)
    return v, np.concatenate([np.stack([i, p, s], -1).reshape(-1, 3), np.stack([i, s, q], -1).reshape(-1, 3)])


def best(fn, repeat: int = 3) -> float:
    times = []
    for _ in range(repeat):
        t = time.perf_counter()
        fn()
        times.append(time.perf_counter() - t)
    return min(times)


def main() -> None:
    print(f"{platform.system()} {platform.machine()}, Python {platform.python_version()}, 200,000 rays, half of them near the edges")
    print(f"{'triangles':>10s}{'tree ms':>10s}{'numba ns/ray':>14s}{'numpy ns/ray':>14s}{'preview ms':>12s}{'load ms':>10s}")
    rng = np.random.default_rng(0)
    o = np.array([-9.0, 1.0, -3.0])
    d = rng.normal(0, 1.4, (200_000, 3)) * [1, 1, 0.5] - o
    for size in (1_000, 5_000, 50_000):
        v, f = bumpy(size)
        mesh = clean(v, f)
        build = best(lambda: clean(v, f).tree)
        rate = [best(lambda k=k: mesh.tree.blocked(o, d, 1.0, k)) / len(d) * 1e9 if k is False or _numba() else np.nan
                for k in (True, False)]
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "ring.obj"
            path.write_text("\n".join(["v %.6f %.6f %.6f" % tuple(p) for p in v] + ["f %d %d %d" % tuple(t + 1) for t in f]))
            cfg = SimConfig(targets=[dict(id="A", shape="mesh", mesh_file=str(path), position_ned_m=(30, 0, 17), dimensions_m=(5, 1, 1))])
            load = best(lambda: scene_preview(cfg), 1)
            again = best(lambda: scene_preview(cfg))
        print(f"{len(f):10,d}{build * 1e3:10.0f}{rate[0]:14.0f}{rate[1]:14.0f}{again * 1e3:12.0f}{(load - again) * 1e3:10.0f}")


if __name__ == "__main__":
    main()
