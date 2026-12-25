"""Background execution. Long tasks run one at a time on a ``QThread``; small ones on a pool."""

from __future__ import annotations

import time
import traceback
from typing import Any, Callable

from PySide6.QtCore import QObject, QRunnable, QThread, QThreadPool, Signal, Slot

from ..core.api import CancelToken, ProgressEvent, SimulationCancelled

MAX_UPDATES_PER_SECOND = 20
# Threads and pools that did not end in time when the window closed. Qt would wait for them, or abort the program, if
# they were deleted, so they stay here until the process ends.
_abandoned: list[object] = []


class _Task(QObject):
    """Lives in the worker thread and calls one core function."""

    progress = Signal(object)
    ended = Signal(str, object, str)      # "done" | "cancelled" | "failed", result or message, traceback

    def __init__(self, fn: Callable[..., Any], token: CancelToken):
        super().__init__()
        self._fn, self._token = fn, token
        self._last, self._stage = 0.0, None

    def _report(self, e: ProgressEvent) -> None:
        now = time.perf_counter()
        if e.stage != self._stage or e.fraction >= 1 or now - self._last >= 1 / MAX_UPDATES_PER_SECOND:
            self._last, self._stage = now, e.stage
            self.progress.emit(e)

    @Slot()
    def run(self) -> None:
        fn, self._fn = self._fn, None
        try:
            result = fn(progress=self._report, cancel=self._token)
        except SimulationCancelled:
            self.ended.emit("cancelled", None, "")
        except MemoryError as exc:
            self.ended.emit("failed", f"not enough memory: {exc}", traceback.format_exc())
        except Exception as exc:          # shown to the user, never lost in the thread
            self.ended.emit("failed", str(exc) or type(exc).__name__, traceback.format_exc())
        else:
            self.ended.emit("done", result, "")


class TaskRunner(QObject):
    """Runs one long task at a time and reports back on the GUI thread."""

    started = Signal(str)
    progress = Signal(object)
    finished = Signal(str, str, object, str)      # name, outcome, result or message, traceback

    def __init__(self, parent: QObject | None = None):
        super().__init__(parent)
        self._thread: QThread | None = None
        self._task: _Task | None = None
        self._token: CancelToken | None = None
        self._name = ""
        self._closed = False
        self.started_at = 0.0

    @property
    def busy(self) -> bool:
        return self._thread is not None

    @property
    def cancelling(self) -> bool:
        """True from the request to cancel until the task has ended."""
        return self._token is not None and self._token.cancelled

    @property
    def name(self) -> str:
        return self._name

    def start(self, name: str, fn: Callable[..., Any]) -> bool:
        """Call ``fn(progress=..., cancel=...)`` in the background. Returns False if a task is running."""
        if self.busy or self._closed:
            return False
        self._name, self._token = name, CancelToken()
        self._thread, self._task = QThread(), _Task(fn, self._token)
        self._task.moveToThread(self._thread)
        self._thread.started.connect(self._task.run)
        self._task.progress.connect(self.progress)
        self._task.ended.connect(self._ended)
        self.started_at = time.perf_counter()
        self._thread.start()
        self.started.emit(name)
        return True

    def cancel(self) -> None:
        if self._token is not None:
            self._token.cancel()

    @Slot(str, object, str)
    def _ended(self, outcome: str, result: object, trace: str) -> None:
        if self._closed:                  # sent before the window closed
            return
        self._thread.quit()
        self._thread.wait()
        self._thread = self._task = self._token = None
        self.finished.emit(self._name, outcome, result, trace)

    def shutdown(self, ms: int) -> bool:
        """Cancel, wait up to ``ms`` and accept no more tasks, for closing the window. False if the task still runs."""
        self._closed = True
        if not self.busy:
            return True
        self.cancel()
        self._thread.quit()
        ended = self._thread.wait(ms)
        if not ended:
            _abandoned.append((self._thread, self._task))
        self._thread = self._task = self._token = None
        return ended


class _Job(QRunnable):
    def __init__(self, owner: "LatestJob", number: int, fn: Callable[[], Any]):
        super().__init__()
        self._owner, self._number, self._fn = owner, number, fn

    def run(self) -> None:
        fn, self._fn = self._fn, None
        if self._number != self._owner.latest:
            return
        try:
            result, error = fn(), ""
        except Exception as exc:
            result, error = None, str(exc) or type(exc).__name__
        finally:
            del fn
        try:
            self._owner._ready.emit(self._number, result, error)
        except RuntimeError:              # the window closed meanwhile
            pass


class LatestJob(QObject):
    """Runs short jobs in the background and delivers only the newest result."""

    done = Signal(object)
    failed = Signal(str)
    _ready = Signal(int, object, str)

    def __init__(self, parent: QObject | None = None):
        super().__init__(parent)
        self.latest = 0
        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(1)
        self._closed = False
        self._ready.connect(self._deliver)

    def submit(self, fn: Callable[[], Any]) -> None:
        if self._closed:
            return
        self.latest += 1
        self._pool.clear()
        self._pool.start(_Job(self, self.latest, fn))

    @Slot(int, object, str)
    def _deliver(self, number: int, result: object, error: str) -> None:
        if number != self.latest:
            return
        if error:
            self.failed.emit(error)
        else:
            self.done.emit(result)

    def close(self) -> None:
        """Drop waiting jobs and later results, and accept no more jobs. Does not wait."""
        self._closed = True
        self.latest += 1
        self._pool.clear()

    def shutdown(self, ms: int) -> bool:
        """Close and wait up to ``ms`` for the running job. False if it still runs."""
        self.close()
        ended = self._pool.waitForDone(ms)
        if not ended:
            self._pool.setParent(None)        # deleting the pool with the window would wait for the job
            _abandoned.append(self._pool)
        return ended
