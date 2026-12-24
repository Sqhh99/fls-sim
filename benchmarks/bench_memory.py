"""Peak memory of every stage of a ping, and how long a cancel takes.

    python benchmarks/bench_memory.py                          # every scenario
    python benchmarks/bench_memory.py --scenario baseline --cancel
    python benchmarks/bench_memory.py --json after.json        # keep the numbers for a comparison

Every measurement runs in a process of its own, because freed memory does not always return to the system.
"Added" is the growth of resident memory during a stage; "process" is the highest resident memory of the process.
"""

from __future__ import annotations

import argparse
import json
import platform
import subprocess
import sys
import threading
import time

# What to image in every scenario. The heavy methods would take many minutes on the large one.
SCENARIOS = {"baseline": ("das", "fft", "subband", "cf", "mvdr", "music", "esprit", "imap", "iaa", "sbl", "l1", "omp"),
             "shadow_demo": ("das", "mvdr", "iaa", "das,cf,mvdr,iaa"),
             "large": ("das", "fft", "subband", "cf", "dsdmas")}


def scenario(name: str):
    from fls_sim.core.config import SimConfig
    from fls_sim.core.config.presets import PRESETS

    if name != "large":
        return PRESETS[name]()
    # Four times the data of the baseline: twice the elements and twice the range. The seafloor is a narrow band, because
    # its extent costs time, not memory.
    return SimConfig.model_validate(dict(
        name="large", array=dict(num_elements=256), receiver=dict(record_range_m=200.0),
        reverberation=dict(min_range_m=50.0, max_range_m=55.0), imaging=dict(max_range_m=200.0)))


def measure_simulation(cfg) -> dict:
    from fls_sim.core.api import warm_up
    from fls_sim.core.engine import prepare, receive, synthesize_echoes
    from fls_sim.core.progress import Reporter
    from fls_sim.core.verify.suite import PeakMemory

    warm_up()                                      # loads the libraries, so only the data counts
    out = {}
    setup = prepare(cfg)
    with PeakMemory() as mem:
        echoes, _ = synthesize_echoes(setup, Reporter(None, None, {}))
    out["echoes"] = (mem.added_mb, mem.peak_mb)
    with PeakMemory() as mem:
        receive(setup, echoes, cfg.seed)
    out["receive"] = (mem.added_mb, mem.peak_mb)
    del echoes
    return out


def measure_ping(cfg) -> dict:
    from fls_sim.core.api import simulate, warm_up
    from fls_sim.core.verify.suite import PeakMemory

    warm_up()
    with PeakMemory() as mem:
        simulate(cfg)
    return {"simulate": (mem.added_mb, mem.peak_mb)}


def _ping(cfg):
    """A ping without the seafloor. The imaging stages need the same memory whatever the data shows."""
    from fls_sim.core.api import SimConfig, simulate, warm_up

    warm_up()
    data = cfg.model_dump()
    data["reverberation"]["enabled"] = False
    return simulate(SimConfig.model_validate(data))


def measure_images(cfg, methods: list[str]) -> dict:
    from fls_sim.core.api import form_images
    from fls_sim.core.verify.suite import PeakMemory

    ping = _ping(cfg)
    t = time.perf_counter()
    with PeakMemory() as mem:
        form_images(ping, cfg, methods)
    return {"+".join(methods): (mem.added_mb, mem.peak_mb, time.perf_counter() - t)}


def measure_cancel(cfg, method: str, full: float) -> dict:
    """Longest time from a cancel to the end of the task, for cancels spread over a run of ``full`` seconds."""
    from fls_sim.core.api import CancelToken, SimulationCancelled, form_images

    ping, worst = _ping(cfg), 0.0
    for share in (0.02, 0.2, 0.5):
        token, asked = CancelToken(), []
        timer = threading.Timer(share * full, lambda: (asked.append(time.perf_counter()), token.cancel()))
        timer.start()
        try:
            form_images(ping, cfg, [method], cancel=token)
        except SimulationCancelled:
            pass
        timer.join()
        worst = max(worst, time.perf_counter() - asked[0])
    return {method: worst}


def child(kind: str, name: str, methods: str = "", seconds: float = 0.0) -> dict:
    """Run one measurement in a new process."""
    got = subprocess.run([sys.executable, __file__, "--child", kind, name, methods, str(seconds)], capture_output=True, text=True)
    if got.returncode:
        raise SystemExit(got.stderr)
    return json.loads(got.stdout.splitlines()[-1])


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--scenario", action="append", choices=list(SCENARIOS))
    ap.add_argument("--method", action="append", help="imaging algorithms, separated by commas to run them together")
    ap.add_argument("--cancel", action="store_true", help="also measure the time from a cancel to the end of the task")
    ap.add_argument("--json", help="write the numbers to this file")
    ap.add_argument("--child", nargs=4, help=argparse.SUPPRESS)
    a = ap.parse_args()
    if a.child:
        kind, name, methods, seconds = a.child
        cfg, methods = scenario(name), [m for m in methods.split(",") if m]
        print(json.dumps(measure_simulation(cfg) if kind == "stages" else measure_ping(cfg) if kind == "ping" else
                         measure_cancel(cfg, methods[0], float(seconds)) if kind == "cancel" else measure_images(cfg, methods)))
        return
    print(f"{platform.system()} {platform.machine()}, Python {platform.python_version()}")
    result: dict = {}
    for name in a.scenario or SCENARIOS:
        rows = result[name] = {}
        print(f"\n{name:30s}{'added MB':>10s}{'process MB':>12s}{'seconds':>9s}")
        jobs = [("stages", ""), ("ping", "")] + [("images", m) for m in a.method or SCENARIOS[name]]
        for kind, methods in jobs:
            for stage, (added, peak, *took) in child(kind, name, methods).items():
                rows[stage] = [round(added, 1), round(peak, 1), *[round(t, 2) for t in took]]
                print(f"{stage[:29]:30s}{added:10.0f}{peak:12.0f}" + (f"{took[0]:9.1f}" if took else ""), flush=True)
        if a.cancel:
            print(f"\n{name + ', cancel':30s}{'worst s':>10s}{'full run s':>12s}")
            for m in a.method or SCENARIOS[name]:
                if "," in m:
                    continue
                full = rows[m][2]
                worst = child("cancel", name, m, full)[m]
                rows[f"cancel {m}"] = [round(worst, 3), round(full, 2)]
                print(f"{m:30s}{worst:10.2f}{full:12.1f}", flush=True)
    if a.json:
        with open(a.json, "w", encoding="utf-8") as fh:
            json.dump(result, fh, indent=1)


if __name__ == "__main__":
    main()
