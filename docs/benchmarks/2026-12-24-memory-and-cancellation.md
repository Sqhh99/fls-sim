---
date: 2026-12-24
type: benchmark
status: recorded
branch: Sqhh99/fix-memory-cancel-shutdown
scope: [core/engine, core/kernels, core/processing, core/beamforming, gui]
related: [../tasks/2026-12-23-memory-cancellation-and-shutdown-stability.md, ../pull-requests/2026-12-24-memory-cancellation-and-shutdown.md]
---

# Benchmark: Peak memory, cancel latency and closing time

- **Date:** 2026-12-24
- **Commit:** `7e0655e` (`Sqhh99/fix-memory-cancel-shutdown`) vs. baseline `d374bb3`
- **Environment:** macOS arm64, Apple M6, 12 cores, 24 GB, Python 3.12.16, Numba backend

The branch starts at `02756e1`, which adds the target library to `d374bb3`. The baseline was measured before that merge.

`0e62495` came later and only adds cancel checks inside the adaptive methods. Compared with `7e0655e`, their images are
bit-identical, their speed is the same, and the longest time between two checks of MUSIC and ESPRIT falls from 0.10 s to 0.01 s.

## 1. Goal & Methodology

`python benchmarks/bench_memory.py --cancel` ran once per version with nothing else running. "Added" is the highest process
memory during a stage minus the memory before it, in MB. "Cancel" is the longest time from a cancel to the end of the method
over several moments of the run, in seconds. Times are single runs, so differences of about 10% mean nothing.

- `baseline` and `shadow_demo` are the built-in scenarios.
- `large` has 256 elements and records 200 m, with a narrow band of seafloor.

## 2. Results

### `baseline`

| Stage | Added before | Added after | Change | Time before | Time after | Cancel before | Cancel after |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `echoes` | 394 | 218 | -45% | - | - | - | - |
| `receive` | 109 | 102 | -6% | - | - | - | - |
| `simulate` | 495 | 274 | -45% | - | - | - | - |
| `das` | 86 | 78 | -10% | 0.3 | 0.3 | 0.05 | 0.01 |
| `fft` | 146 | 121 | -17% | 0.1 | 0.1 | 0.06 | 0.02 |
| `subband` | 104 | 79 | -24% | 1.9 | 1.6 | 0.08 | 0.01 |
| `cf` | 249 | 141 | -43% | 0.5 | 0.4 | 0.05 | 0.00 |
| `mvdr` | 1,346 | 524 | -61% | 13.5 | 13.2 | 0.74 | 0.03 |
| `music` | 1,233 | 511 | -59% | 24.1 | 26.8 | 1.34 | 0.07 |
| `esprit` | 1,315 | 520 | -60% | 30.1 | 27.4 | 1.51 | 0.06 |
| `imap` | 179 | 125 | -30% | 0.6 | 0.4 | 0.04 | 0.00 |
| `iaa` | 1,416 | 186 | -87% | 24.9 | 16.4 | 1.50 | 0.01 |
| `sbl` | 1,355 | 181 | -87% | 39.3 | 33.2 | 3.85 | 0.00 |
| `l1` | 134 | 110 | -18% | 5.1 | 3.4 | 0.19 | 0.01 |
| `omp` | 165 | 132 | -20% | 2.0 | 1.2 | 0.57 | 0.02 |

### `shadow_demo`

| Stage | Added before | Added after | Change | Time before | Time after | Cancel before | Cancel after |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `echoes` | 224 | 144 | -36% | - | - | - | - |
| `receive` | 44 | 61 | +39% | - | - | - | - |
| `simulate` | 278 | 155 | -44% | - | - | - | - |
| `das` | 40 | 42 | +4% | 0.4 | 0.3 | 0.03 | 0.01 |
| `mvdr` | 1,261 | 447 | -65% | 16.7 | 11.0 | 0.42 | 0.04 |
| `iaa` | 1,768 | 222 | -87% | 15.6 | 12.8 | 1.20 | 0.00 |
| `das+cf+mvdr+iaa` | 1,886 | 594 | -69% | 30.7 | 24.3 | - | - |

### `large`

| Stage | Added before | Added after | Change | Time before | Time after | Cancel before | Cancel after |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `echoes` | 1,221 | 564 | -54% | - | - | - | - |
| `receive` | 402 | 411 | +2% | - | - | - | - |
| `simulate` | 1,690 | 712 | -58% | - | - | - | - |
| `das` | 300 | 213 | -29% | 2.6 | 1.4 | 0.15 | 0.07 |
| `fft` | 580 | 167 | -71% | 0.4 | 0.3 | 0.57 | 0.04 |
| `subband` | 482 | 100 | -79% | 5.2 | 3.0 | 0.12 | 0.04 |
| `cf` | 455 | 254 | -44% | 3.5 | 1.6 | 0.18 | 0.00 |
| `dsdmas` | 2,060 | 324 | -84% | 7.3 | 3.7 | 0.17 | 0.03 |

### Repeated comparisons in the window

Process memory after each of six comparisons with 14 algorithms, in MB:

| Run | 1 | 2 | 3 | 4 | 5 | 6 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Before | 2,250 | 3,190 | 4,052 | 4,962 | 5,851 | 6,766 |
| After | 1,154 | 1,223 | 1,179 | 1,149 | 1,151 | 1,117 |

### Closing the window

Time in `closeEvent`, in seconds. The process ended right after it in every case, before and after.

| State | Before | After |
| --- | ---: | ---: |
| Kernels being prepared | 1.03 | 0.62 |
| Simulation | 0.02 | 0.02 |
| Comparison, `sbl` | 1.79 | 0.00 |
| Comparison, `esprit` | 1.18 | 0.06 |

## 3. Analysis & Takeaways

- **The growth in Compare was a leak.** A signal connection held each plot, so every redraw kept all earlier images. This was
  the largest cost in long sessions: about 900 MB per comparison.
- **Heavy beamformers** used one full set of covariance matrices per core. Bounded batches and at most 8 threads cut that by 59%
  to 87% without a measurable loss of speed.
- **Batch size matters.** Batches of 2 MB made MVDR about twice as slow, because the threads then wait for the interpreter.
  Hence 12 MB for the adaptive methods.
- **Not improved:** `receive` on its own adds as much as before, and 17 MB more in `shadow_demo`; the reason was not looked
  into. Within `simulate` it works in place, which the total shows. `das` on `shadow_demo` is unchanged.
