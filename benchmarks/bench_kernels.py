"""Speed and memory of the echo kernels on this machine.

    python benchmarks/bench_kernels.py                      # every backend found here
    python benchmarks/bench_kernels.py --backend torch --full   # full seafloor on the GPU
"""

from __future__ import annotations

import argparse
import platform
import time

import numpy as np

from fls_sim.core.config import SimConfig
from fls_sim.core.engine import prepare, simulate
from fls_sim.core.kernels import ScattererBatch, available_backends, make_kernel
from fls_sim.core.verify.suite import PeakMemory


def scatterers(setup, count: int) -> ScattererBatch:
    """Real seafloor scatterers spread over the whole range."""
    floor = setup.seafloor
    rng = np.random.default_rng(0)
    r = np.sort(rng.uniform(floor.r0, floor.r0 + floor.num_rings * floor.dr, count))
    pos = floor.positions(r, rng.uniform(floor.u0, -floor.u0, count))
    return ScattererBatch(pos, np.zeros_like(pos), rng.normal(size=count) + 1j * rng.normal(size=count), "seafloor")


def timed(method: str, backend: str, setup, count: int, device: str) -> tuple[float, float]:
    """Seconds and added memory, after a warm-up that excludes compilation."""
    batch, best, mem_mb = scatterers(setup, count), np.inf, 0.0
    for _ in range(2):
        with PeakMemory() as mem:
            k = make_kernel(method, backend, device)
            t = time.perf_counter()
            k.begin(setup.plan)
            step = getattr(k, "batch_size", count)
            for i in range(0, count, step):
                k.add(ScattererBatch(batch.pos_w[i:i + step], batch.vel_w[i:i + step], batch.amp[i:i + step], "seafloor"))
            k.finish()
            best = min(best, time.perf_counter() - t)
        mem_mb = max(mem_mb, mem.added_mb)
    return best, mem_mb


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--backend", action="append", choices=["torch", "numba", "numpy"])
    ap.add_argument("--device", default="cuda")
    ap.add_argument("--count", type=int, action="append")
    ap.add_argument("--full", action="store_true", help="also run the complete baseline ping")
    ap.add_argument("--direct", type=int, default=0, help="also time the direct kernel with this many scatterers")
    a = ap.parse_args()
    setup = prepare(SimConfig())
    print(f"{platform.system()} {platform.machine()}, Python {platform.python_version()}, 128 elements, 100 m ping")
    print(f"{'kernel':28s}{'scatterers':>12s}{'seconds':>10s}{'ns/path':>9s}{'added MB':>10s}")
    for b in a.backend or available_backends():
        if b == "torch":
            import torch

            print("GPU:", torch.cuda.get_device_name() if torch.cuda.is_available() else f"none, using {a.device}")
        for n in a.count or [10_000, 200_000]:
            s, mb = timed("spectral", b, setup, n, a.device)
            print(f"{'spectral ' + b:28s}{n:12,d}{s:10.2f}{s / n / 128 * 1e9:9.0f}{mb:10.0f}")
        if a.direct and b != "torch":
            s, mb = timed("direct", b, setup, a.direct, a.device)
            print(f"{'direct ' + b:28s}{a.direct:12,d}{s:10.2f}{s / a.direct / 128 * 1e9:9.0f}{mb:10.0f}")
        if a.full:
            cfg = SimConfig.model_validate({"compute": {"backend": b, "device": a.device}})
            with PeakMemory() as mem:
                ping = simulate(cfg)
            print(f"{'full ping ' + b:28s}{ping.truth.seafloor_scatterers:12,d}{ping.stats.elapsed_s:10.1f}"
                  f"{'':9s}{mem.added_mb:10.0f}")


if __name__ == "__main__":
    main()
