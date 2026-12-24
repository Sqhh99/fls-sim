---
date: 2026-12-24
type: pull-request
status: ready
branch: Sqhh99/fix-memory-cancel-shutdown
scope: [core/engine, core/kernels, core/processing, core/beamforming, core/verify, gui, packaging, tests]
related: [../tasks/2026-12-23-memory-cancellation-and-shutdown-stability.md, ../benchmarks/2026-12-24-memory-and-cancellation.md]
---

# PR: Lower peak memory, prompt cancel and clean exit

- **Date:** 2026-12-24
- **Branch:** `Sqhh99/fix-memory-cancel-shutdown` → `main` (base: `02756e1`)
- **Related records:** [task list](../tasks/2026-12-23-memory-cancellation-and-shutdown-stability.md),
  [benchmark](../benchmarks/2026-12-24-memory-and-cancellation.md)

## Related

"再添加一个task，还需要添加一些优化，软件开启计算后，内存占用特别大，看看是否可以优化，并且有时候，软件启动对比运行后，无法取消运行；关闭软件后，软件程序可能依然还在后台占用"

## What changed

**For users**

- **Memory:** a simulation adds 44% to 58% less memory. MVDR, MUSIC and ESPRIT add about 60% less, IAA and SBL 87% less.
- **Compare no longer leaks.** Every comparison used to keep all earlier images. Six runs with 14 algorithms ended at 6.8 GB and
  now end at 1.1 GB.
- **Cancel:** the window shows "cancelling..." at once. The slowest method, SBL, needed up to 3.9 s to stop; all measured methods
  now stop within 0.1 s on the same machine. Images that are already finished stay.
- **Closing:** the window waits at most 3 s for background work, then the process ends in any case.
- A comparison could fail to draw because of a wrong value type for the "too few beams" hint. This is fixed.

**For developers**

- Long loops take `check=`, which raises to cancel. `_parallel` also stops its running jobs, not only the waiting ones.
- `receive(..., overwrite=True)` works in the echo buffer. The default still leaves the input unchanged.
- `form_images(..., keep=False)` hands images over without collecting them. Oversampled echoes exist only while a method needs them.
- `python benchmarks/bench_memory.py --cancel` measures all of this again.
- `fls-sim-gui --smoke-test start|run|compare` closes the window in the middle of work. The release workflow now runs it on the
  packages.

## Type of change

- [x] Bug fix
- [ ] New feature
- [x] Performance or refactoring (no behavior change intended)
- [ ] Docs, CI, or build only

## Risks & Compatibility

- Configuration files and exports are unchanged.
- With `single_precision_accumulation` on, Numba now really sums in `complex64`, so results of such files change by rounding.
  It is off by default.
- Beamformers use at most 8 threads. On machines with many more cores the heavy methods may be slower than before.
- Compiling the kernels on the first start cannot be interrupted. Closing then takes up to 3 s and the compilation is dropped.
- `compute.memory_cap_mb` limits batches, not the spectrum itself.
- Hangs of several minutes after closing were not reproduced here. The code that allowed them, unlimited and 60 s waits, is gone.

## How it was tested

Run on macOS arm64, Python 3.12, Numba backend, unless noted.

- [x] Full `pytest` suite, including slow, timing and MATLAB tests: all pass, 1 skipped (PyTorch), with 18 new tests.
- [x] `fls-sim verify --full`: 28 of 28.
- [x] Same scenes with `main` and this branch: 48 of 49 arrays are bit-identical, including ADC and IQ data. `slsc` differs by
  1.1e-7 relative.
- [x] The test for the Compare leak fails when the leak is put back.
- [x] macOS package from PyInstaller: run, compare, interface in three languages, and closing during start, run and compare.
  The process ended within 0.1 s, on a real display and offscreen.
- [x] Packages for Windows x64, macOS arm64 and macOS x64, built from `7e0655e` by the
  [release workflow](https://github.com/Sqhh99/fls-sim/actions/runs/51636241855) without publishing: closing during start, run and compare left no process behind. The next commit
  only adds cancel checks to the adaptive beamformers.
- [ ] CI on Ubuntu, Windows and macOS for the last commit: see the checks of this pull request. In the run above, Ubuntu with
  Python 3.11 failed, because MUSIC and ESPRIT worked for up to 2.4 s between two cancel checks on that slow machine. `0e62495`
  fixes this; the images stay bit-identical.
  The next run passed there but failed once on Python 3.13: a test looked for released pings while a job for the 3D view still
  held one. The test now waits for that job; the program did not change.
- [ ] By hand on a Windows desktop: not done, the workflow has no real display.
- [ ] PyTorch/CUDA backend: not run, no such device here.

## AI assistance

Written with Claude Code; the checks above were run by it.
