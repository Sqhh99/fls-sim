"""Progress reporting and cancellation, free of any GUI dependency."""

from __future__ import annotations

import os
import threading
import time
from dataclasses import dataclass
from typing import Callable

import psutil


class SimulationCancelled(Exception):
    """Raised between batches when the caller cancels a run."""


class CancelToken:
    """Thread-safe flag shared between the caller and a running task."""

    def __init__(self) -> None:
        self._event = threading.Event()

    def cancel(self) -> None:
        self._event.set()

    @property
    def cancelled(self) -> bool:
        return self._event.is_set()

    def raise_if_cancelled(self) -> None:
        if self._event.is_set():
            raise SimulationCancelled("cancelled by the user")


@dataclass(frozen=True)
class ProgressEvent:
    stage: str
    fraction: float        # 0..1 over the whole task
    message: str
    elapsed_s: float
    memory_mb: float       # resident memory of the process


ProgressFn = Callable[[ProgressEvent], None]
Check = Callable[[], None]     # raises SimulationCancelled to stop the work around it; safe to call from any thread


def never() -> None:
    """The check of work that nobody can cancel."""


class Reporter:
    """Maps stage progress onto the overall task and tracks peak memory."""

    def __init__(self, progress: ProgressFn | None, cancel: CancelToken | None, stages: dict[str, float]):
        self._fn, self._cancel = progress, cancel
        total = sum(stages.values()) or 1.0
        self._span: dict[str, tuple[float, float]] = {}
        acc = 0.0
        for name, weight in stages.items():
            self._span[name] = (acc / total, weight / total)
            acc += weight
        self._proc = psutil.Process(os.getpid())
        self.start = time.perf_counter()
        self.start_mb = self._rss()
        self.peak_mb = self.start_mb

    def _rss(self) -> float:
        return self._proc.memory_info().rss / 1e6

    @property
    def cancel(self) -> CancelToken | None:
        """The token of this task, for the tasks it starts itself."""
        return self._cancel

    @property
    def elapsed(self) -> float:
        return time.perf_counter() - self.start

    def check(self) -> None:
        """Stop here if the task was cancelled. Cheap, so long loops call it often."""
        if self._cancel is not None:
            self._cancel.raise_if_cancelled()

    def update(self, stage: str, fraction: float, message: str = "") -> None:
        """Report progress, then stop here if the task was cancelled."""
        mem = self._rss()
        self.peak_mb = max(self.peak_mb, mem)
        if self._fn is not None:
            base, width = self._span.get(stage, (0.0, 1.0))
            frac = min(1.0, base + width * min(max(fraction, 0.0), 1.0))
            self._fn(ProgressEvent(stage, frac, message, self.elapsed, mem))
        self.check()
