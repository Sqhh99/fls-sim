"""Application state: the current configuration and the results it produced."""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import QObject, Signal

from ..core.api import PingResult, SceneMeasurement, SimConfig, SonarImage, VerificationReport


@dataclass(frozen=True)
class Results:
    """Output of a run together with the configuration that made it."""

    cfg: SimConfig
    ping: PingResult
    image: SonarImage | None = None
    measurements: tuple[SceneMeasurement, ...] = ()


class AppState(QObject):
    configChanged = Signal(object)     # SimConfig, always valid
    resultsChanged = Signal(object)    # Results or None
    reportChanged = Signal(object)     # VerificationReport
    staleChanged = Signal(bool)

    def __init__(self, cfg: SimConfig, parent: QObject | None = None):
        super().__init__(parent)
        self.cfg = cfg
        self.results: Results | None = None
        self.report: VerificationReport | None = None
        self._stale = False

    @property
    def stale(self) -> bool:
        """True when the results on screen come from an earlier configuration."""
        return self._stale

    def set_config(self, cfg: SimConfig) -> None:
        self.cfg = cfg
        self.configChanged.emit(cfg)
        self._update_stale()

    def set_results(self, results: Results | None) -> None:
        self.results = results
        self.resultsChanged.emit(results)
        self._update_stale()

    def set_report(self, report: VerificationReport) -> None:
        self.report = report
        self.reportChanged.emit(report)

    def _update_stale(self) -> None:
        # The export folder and format do not change what was simulated.
        stale = self.results is not None and self.results.cfg.model_dump(exclude={"output", "name"}) != \
            self.cfg.model_dump(exclude={"output", "name"})
        if stale != self._stale:
            self._stale = stale
            self.staleChanged.emit(stale)
