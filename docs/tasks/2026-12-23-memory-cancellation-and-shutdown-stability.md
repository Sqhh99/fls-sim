---
date: 2026-12-23
updated: 2026-12-24
type: task-list
status: completed
scope: [core/engine, core/kernels, core/processing, core/beamforming, gui/workers, gui/main_window, gui/views/compare, packaging, tests]
related: [../pull-requests/2026-12-24-memory-cancellation-and-shutdown.md, ../benchmarks/2026-12-24-memory-and-cancellation.md]
---

# Task List: Memory Optimization, Compare Cancellation & Clean App Shutdown

- **Created:** 2026-12-23 · **Last updated:** 2026-12-24
- **Goal:** Substantially reduce peak memory usage during simulation and imaging, ensure Compare and long-running tasks cancel promptly and reliably, and guarantee that closing the desktop application never leaves a lingering background process.
- **Originating request:** "再添加一个task，还需要添加一些优化，软件开启计算后，内存占用特别大，看看是否可以优化，并且有时候，软件启动对比运行后，无法取消运行；关闭软件后，软件程序可能依然还在后台占用"
- **Scope / Non-goals:**
  - *In scope:* Peak RSS reduction across echo synthesis, receiver chain, matched filtering, beamforming, and Compare view; cooperative cancellation through thread pools and iterative algorithms; bounded, leak-free GUI and process shutdown; regression tests and benchmarks.
  - *Non-goals:* Rewriting the core engine in C++/Rust or altering verified acoustic physics / numerical accuracy guarantees (`fls-sim verify` must stay green).

## Progress summary

| Phase | Total | Done | In Progress | Todo | Blocked | Deferred | Cancelled |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Phase 1 — Diagnosis, Profiling & Baselines | 3 | 3 | 0 | 0 | 0 | 0 | 0 |
| Phase 2 — Memory Footprint Optimization | 4 | 4 | 0 | 0 | 0 | 0 | 0 |
| Phase 3 — Responsive Compare & Compute Cancellation | 3 | 3 | 0 | 0 | 0 | 0 | 0 |
| Phase 4 — Clean Shutdown & Process Exit | 3 | 3 | 0 | 0 | 0 | 0 | 0 |
| Phase 5 — Regression Tests & Benchmarks | 2 | 2 | 0 | 0 | 0 | 0 | 0 |
| **Total** | **15** | **15** | **0** | **0** | **0** | **0** | **0** |

## Next up / Handoff notes
- **Current focus:** none, all tasks are done. See the [PR record](../pull-requests/2026-12-24-memory-cancellation-and-shutdown.md).
- **Open points:** hangs of minutes after closing were never reproduced, only their possible causes removed. If one is seen again,
  note the state of the window and the platform.
- **Initial code findings (before the change):**
  - *Memory:* `engine.py` allocates full `complex128` echo spectra (`total`, then `spec = echoes * 1.0` in `receive()`, plus `float64` `volts` and `adc * np.float64(lsb)` for IQ); `spectral.py` ignores `single_precision` under the Numba backend; `matched_filter.py` materializes 16× oversampled `comp.full()` for all elements; `beamforming/image.py` spawns `os.cpu_count()` parallel workers that each allocate adaptive/sparse matrix batches simultaneously; `compare.py` retains all compared `SonarImage` + `Display` pyramids in memory.
  - *Compare cancellation:* `core/beamforming/image.py` `_parallel()` uses `with ThreadPoolExecutor(...) as pool:` which blocks in `__exit__` (`shutdown(wait=True)`) waiting for all in-flight worker threads to finish; iterative/heavy algorithms (`adaptive.py`, `rows.py`, `channels.py`, `spectral.py`, `matched_filter.py`) and `tasks.py` `on_image()` (`prepare_display` + `measure_image`) do not check `CancelToken`.
  - *Lingering background process:* `MainWindow.closeEvent()` calls `self.hide()` first, then calls `self.runner.shutdown()` (`QThread.wait()` with no timeout) followed by sequential `job.wait(60_000)` across five `LatestJob` pools (including uninterruptible Numba warmup), leaving the invisible process running for minutes or indefinitely until all workers unwind.

---

## Phase 1 — Diagnosis, Profiling & Baselines

- [x] **P1-01** Profile peak RSS and per-stage memory allocations across simulation, imaging, and Compare — `done` (2026-12-24, `7e0655e`) · `P0`
  - Measure RSS and peak memory delta on `baseline`, `shadow_demo`, and high-element / long-range scenarios across `synthesize_echoes`, `receive`, `down_convert`, `compress`, `beamform_image`, and multi-algorithm `compare`.
  - **Acceptance:** Baseline memory profile recorded with clear breakdown of top memory consumers and target RSS reduction goals.
  - **Result:** Peak memory per stage and method in the [benchmark](../benchmarks/2026-12-24-memory-and-cancellation.md). Top consumers: covariance matrices per core (1.2 to 2.1 GB), echo spectra (up to 1.2 GB), and plots leaked by Compare (about 900 MB per comparison). No numeric reduction goal was fixed in advance.
- [x] **P1-02** Map all non-cancellable execution hotspots in Compare and simulation — `done` (2026-12-24, `7e0655e`) · `P0`
  - Audit every stage invoked by `tasks.compare`, `tasks.closed_loop`, `tasks.run`, and `tasks.golden` (`engine.py`, `matched_filter.py`, `imaging.py`, `beamforming/image.py`, `adaptive.py`, `rows.py`, `spectral.py`, `verify/compare.py`) to list every code path where `CancelToken` is not checked for >0.5 s.
  - **Acceptance:** Complete hotspot checklist with worst-case cancel latency measured for heavy methods (e.g., `iaa`, `sbl`, `l1`, `mvdr`, `music`, `esprit`, `subband`, `fft`).
  - **Result:** Worst cancel before: `sbl` 3.85 s, `esprit` 1.51 s, `iaa` 1.50 s, `music` 1.34 s, `mvdr` 0.74 s, `fft` 0.57 s, `omp` 0.57 s; all others below 0.2 s.
- [x] **P1-03** Trace post-close background process hangs on macOS and Windows — `done` (2026-12-24, `7e0655e`) · `P0`
  - Reproduce window close during (a) initial Numba `warmer`, (b) active simulation, (c) active multi-algorithm Compare, and (d) idle after Compare, inspecting live threads and exit behavior in `MainWindow.closeEvent`, `TaskRunner.shutdown`, `LatestJob`, and `gui/app.py`.
  - **Acceptance:** Root causes confirmed for every case where the OS process remains alive after the window disappears.
  - **Result:** Closing took 1.0 to 1.8 s in `closeEvent` on macOS during warm-up and Compare. Hangs of minutes were not reproduced; the code allowed them through an unlimited `QThread.wait()` and five waits of 60 s. Windows was not traced.

---

## Phase 2 — Memory Footprint Optimization

- [x] **P2-01** Eliminate redundant full-array copies in `engine.py` and `receiver/` — `done` (2026-12-24, `7e0655e`) · `P0` · `depends: P1-01`
  - Refactor `synthesize_echoes`, `receive`, and `down_convert` to process in-place or in element chunks where safe (avoiding simultaneous copies of `total`, `part.data`, `spec`, `volts`, and full-record `float64` ADC arrays), and release large temporary arrays as soon as each stage finishes.
  - **Acceptance:** Peak RSS during `simulate()` drops measurably on large configs while `fls-sim verify` and all `tests/test_engine_io.py` / `tests/test_physics.py` checks pass within existing tolerances.
  - **Result:** `simulate` adds 44% to 58% less. Golden and physics checks pass, and ADC and IQ data are bit-identical.
- [x] **P2-02** Respect `single_precision_accumulation` and `memory_cap_mb` across CPU/Numba kernels — `done` (2026-12-24, `7e0655e`) · `P1` · `depends: P1-01`
  - Support `complex64` accumulation in the Numba spectral kernel path (`core/kernels/spectral.py`, `numba_ops.py`) when configured, and ensure batch/FFT working sets stay within `compute.memory_cap_mb`.
  - **Acceptance:** Peak memory in `SpectralKernel` scales within configured `memory_cap_mb` across both NumPy and Numba backends with no accuracy regression on `fls-sim verify`.
  - **Result:** `complex64` sums for Numba, and the grid now counts toward the cap when batches are sized. The grid itself is not split, so a cap below its size cannot be kept.
- [x] **P2-03** Reduce peak memory in matched filtering and parallel beamforming — `done` (2026-12-24, `7e0655e`) · `P0` · `depends: P1-01`
  - Avoid computing `comp.full()` unless selected methods require it (e.g., `fft`/`subband`-only runs), tune worker concurrency and chunk sizes in `core/beamforming/image.py` / `adaptive.py` / `rows.py` so `os.cpu_count()` threads do not multiply peak matrix buffers unchecked, and prefer `complex64`/`float32` where accuracy permits.
  - **Acceptance:** Multi-algorithm Compare and heavy beamformers (`mvdr`, `iaa`, `sbl`, `music`, `esprit`) show significantly lower peak RSS with unchanged image metrics.
  - **Result:** `mvdr`, `music`, `esprit` add 59% to 65% less, `iaa` and `sbl` 87% less. Images are bit-identical except `slsc` (1.1e-7 relative).
- [x] **P2-04** Bound GUI memory retention in Compare, Imaging, and AppState — `done` (2026-12-24, `7e0655e`) · `P1` · `depends: P1-01`
  - Audit `gui/views/compare.py`, `gui/views/imaging.py`, `gui/display.py`, and `gui/state.py` to release stale `PingResult` / `SonarImage` / `Display` pyramids promptly when clearing, switching configs, or running a new ping, and avoid duplicating large arrays per compared method.
  - **Acceptance:** Repeated Run/Compare cycles do not exhibit unbounded RSS growth; clearing or replacing results returns memory predictably.
  - **Result:** Six comparisons with 14 algorithms: 6,766 MB before, 1,117 MB after, without growth. The cause was a signal connection that kept every plot.

---

## Phase 3 — Responsive Compare & Compute Cancellation

- [x] **P3-01** Propagate `CancelToken` into beamforming workers and iterative algorithms — `done` (2026-12-24, `7e0655e`) · `P0` · `depends: P1-02`
  - Thread `cancel` checks into `_parallel` worker tasks, `adaptive.py` block loops, `rows.py` iterative loops (`iaa`, `sbl`, `l1`, `rl`, `clean`, `omp`), `channels.py` (`imap`, `slsc`), `spectral.py` (`far_field_fft`, `subband`), `matched_filter.py`, `receive()`, and `ground_truth()`.
  - **Acceptance:** Every long-running compute loop checks cancellation frequently enough to abort within ~1 s (and never waits for an entire heavy algorithm to finish).
  - **Result:** All long loops call `check`. Worst cancel in the benchmark: 0.07 s. A slow CI machine showed 2.4 s for `music`, fixed in `0e62495`. The longest gap found elsewhere is 0.72 s, in the golden checks.
- [x] **P3-02** Fix `ThreadPoolExecutor` blocking on cancel in `core/beamforming/image.py` and `gui/tasks.py` — `done` (2026-12-24, `7e0655e`) · `P0` · `depends: P3-01`
  - Ensure `_parallel()` signals in-flight workers to abort immediately and exits promptly (`cancel_futures=True`, cooperative stop flag, bounded join) instead of hanging inside `ThreadPoolExecutor.__exit__`, and check `cancel` before/inside `on_image` (`prepare_display`, `measure_image`) in `gui/tasks.py`.
  - **Acceptance:** Cancelling Compare mid-run—including during slow sparse/subspace methods—consistently transitions to `cancelled` within 1–2 seconds and delivers no further `imageReady` emissions after cancel.
  - **Result:** `_parallel` stops its running jobs through an event. Images that arrive after a cancel are dropped.
- [x] **P3-03** Harden Cancel UI feedback and state consistency in `MainWindow` and `CompareView` — `done` (2026-12-24, `7e0655e`) · `P1` · `depends: P3-02`
  - Display an immediate "Cancelling…" status and disable repeat clicks while cancellation is unwinding; ensure `CompareView` ignores late/stale worker signals and preserves already-valid prior results cleanly when cancelled.
  - **Acceptance:** Clicking Cancel during Compare updates status immediately, never leaves UI controls stuck in busy/disabled state, and allows starting a new run immediately after cancel completes.
  - **Result:** The status shows "cancelling..." at once and Cancel is disabled until the task has ended.

---

## Phase 4 — Clean Shutdown & Process Exit

- [x] **P4-01** Add bounded shutdown and cancellation for `TaskRunner` and `LatestJob` pools — `done` (2026-12-24, `7e0655e`) · `P0` · `depends: P3-02`
  - Refactor `TaskRunner.shutdown()` and `LatestJob` (`gui/workers.py`) to cancel pending/active jobs cooperatively, support explicit short shutdown timeouts (instead of unbounded `QThread.wait()` and five sequential 60 s waits), and clear queued `QRunnable` items (`QThreadPool.clear()`).
  - **Acceptance:** `MainWindow.closeEvent()` completes within a strict bounded timeout (e.g., <= 3–5 s) even when Compare, simulation, or Numba warmup is actively running.
  - **Result:** All waits share `CLOSE_LIMIT_S` = 3 s. What still runs is given up and ends with the process.
- [x] **P4-02** Prevent invisible lingering processes on close — `done` (2026-12-24, `7e0655e`) · `P0` · `depends: P4-01`
  - Update `MainWindow.closeEvent()` and `gui/app.py` so closing while a task is running either prompts/shows brief closing feedback or cancels cleanly before exiting, ensures all auxiliary timers/windows/threads stop, and guarantees the OS process terminates cleanly (both in `python -m fls_sim.gui` and `fls-sim-gui` entry points).
  - **Acceptance:** Closing the main window during any state (idle, warming up, running simulation, running Compare, mid-cancel) always terminates the process promptly with exit code 0 and zero orphaned threads/processes.
  - **Result:** Tested as a separate process for start, run and compare: exit code 0 and nothing left.
- [x] **P4-03** Verify clean termination on packaged Windows and macOS builds — `done` (2026-12-24, `7e0655e`) · `P1` · `depends: P4-02`
  - Test packaged `fls-sim-gui.exe` (Windows) and `FLS Simulator.app` (macOS) when closed immediately after launch, during simulation, and during multi-algorithm Compare; verify no residual process remains in Task Manager / Activity Monitor.
  - **Acceptance:** Manual and automated smoke checks confirm zero lingering background processes on both platforms.
  - **Result:** The [release workflow](https://github.com/Sqhh99/fls-sim/actions/runs/51636241855) closed the packages for Windows x64, macOS arm64 and macOS x64 during start, run and compare; no process was left. The macOS arm64 package was also closed on a real display. Not checked by hand on a Windows desktop.

---

## Phase 5 — Regression Tests & Benchmarks

- [x] **P5-01** Add automated tests for Compare cancellation and non-hanging window shutdown — `done` (2026-12-24, `7e0655e`) · `P0` · `depends: P3-03, P4-02`
  - Add pytest cases in `tests/test_beamforming.py` and `tests/test_gui.py` verifying mid-run cancellation of heavy Compare methods completes within a tight timeout and closing `MainWindow` while background tasks/jobs are active returns promptly without deadlocking.
  - **Acceptance:** New tests run reliably in CI (no flakiness) and fail if blocking `ThreadPoolExecutor` cancel or unbounded shutdown regresses.
  - **Result:** 18 new test functions. Putting the plot leak back makes its test fail.
- [x] **P5-02** Add memory benchmark and verify zero numerical regressions — `done` (2026-12-24, `7e0655e`) · `P1` · `depends: P2-04`
  - Add a repeatable memory benchmark under `benchmarks/` comparing peak RSS across representative scenarios, and run full `pytest` + `fls-sim verify`.
  - **Acceptance:** Benchmark documents before/after peak RSS improvements and full test + verification suite passes cleanly.
  - **Result:** `benchmarks/bench_memory.py`. Full `pytest` passes, `fls-sim verify --full` 28 of 28.
