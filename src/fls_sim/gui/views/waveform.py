"""Raw element data: waveforms, spectra and spectrograms on a 1x1, 2x2 or 4x4 grid."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pyqtgraph as pg
from PySide6 import QtWidgets
from PySide6.QtCore import QRectF, Slot
from scipy import signal

from ...core.api import PingResult
from .. import theme
from ..i18n import tr
from ..state import AppState, Results
from ..workers import LatestJob
from .common import caption

MODES = ("Waveform", "Spectrum", "Spectrogram")
LAYOUTS = {"1 \u00d7 1": 1, "2 \u00d7 2": 2, "4 \u00d7 4": 4}
SPECTROGRAM_RANGE_DB = 70.0
CACHED_PANELS = 64               # four pages of the largest grid


@dataclass(frozen=True)
class Panel:
    channel: int
    x: np.ndarray                 # ms, or kHz
    y: np.ndarray                 # V, or dB re 1 V^2/Hz
    image: np.ndarray | None = None   # (kHz, ms) dB for the spectrogram


def analyze(ping: PingResult, channel: int, mode: str, without_tvg: bool) -> Panel:
    """Data for one plot. Waveforms keep every sample; the plot thins them for display only."""
    v = ping.volts(channel)
    if without_tvg:
        v = v * 10.0 ** (-ping.tvg_db / 20.0)
    if mode == "Waveform":
        return Panel(channel, (ping.t0 + np.arange(v.size) / ping.fs) * 1e3, v)
    if mode == "Spectrum":
        f, p = signal.welch(v, ping.fs, nperseg=min(8192, v.size), detrend=False)
        return Panel(channel, f / 1e3, 10 * np.log10(np.maximum(p, 1e-30)))
    f, t, p = signal.spectrogram(v, ping.fs, nperseg=min(512, v.size), noverlap=min(384, v.size * 3 // 4), detrend=False)
    return Panel(channel, t * 1e3, f / 1e3, 10 * np.log10(np.maximum(p, 1e-30)).astype(np.float32))


class WaveformView(QtWidgets.QWidget):
    def __init__(self, state: AppState, parent=None):
        super().__init__(parent)
        self.results: Results | None = None
        self._cache: dict[tuple, Panel] = {}
        self.plots: list[pg.PlotItem] = []
        self.items: list = []
        self._layout: tuple | None = None

        self.first = QtWidgets.QSpinBox()
        self.step = QtWidgets.QSpinBox()
        self.step.setRange(1, 1024)
        for q in (self.first, self.step):
            q.setButtonSymbols(QtWidgets.QAbstractSpinBox.ButtonSymbols.NoButtons)
            q.setFixedWidth(52)
            q.setKeyboardTracking(False)
        self.grid = QtWidgets.QComboBox()
        self.grid.addItems(list(LAYOUTS))
        self.grid.setCurrentIndex(1)
        self.mode = QtWidgets.QComboBox()
        for m in MODES:
            self.mode.addItem(tr(m), m)
        self.no_tvg = QtWidgets.QCheckBox(tr("Remove TVG"))
        self.no_tvg.setToolTip(tr("Show the voltage before the time-varying gain"))
        self.back = QtWidgets.QPushButton(tr("Previous"))
        self.next = QtWidgets.QPushButton(tr("Next"))
        self.reset = QtWidgets.QPushButton(tr("Reset zoom"))
        bar = QtWidgets.QHBoxLayout()
        bar.setContentsMargins(10, 8, 10, 6)
        bar.setSpacing(6)
        for name, w in ((tr("First channel"), self.first), (tr("Every"), self.step), (tr("Grid"), self.grid),
                        (tr("Show"), self.mode)):
            q = caption(name)
            q.setBuddy(w)
            w.setAccessibleName(name)
            bar.addWidget(q)
            bar.addWidget(w)
            bar.addSpacing(6)
        bar.addWidget(self.no_tvg)
        bar.addStretch(1)
        for w in (self.back, self.next, self.reset):
            bar.addWidget(w)
        self.canvas = pg.GraphicsLayoutWidget()
        self.empty = QtWidgets.QLabel(tr("Press Run to simulate a ping. The raw data of every element appears here."))
        self.empty.setObjectName("muted")
        self.empty.setAlignment(pg.QtCore.Qt.AlignmentFlag.AlignCenter)
        self.stack = QtWidgets.QStackedWidget()
        self.stack.addWidget(self.empty)
        self.stack.addWidget(self.canvas)
        col = QtWidgets.QVBoxLayout(self)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(0)
        col.addLayout(bar)
        col.addWidget(self.stack, 1)

        self.job = LatestJob(self)
        self.job.done.connect(self._draw)
        self.first.valueChanged.connect(self.refresh)
        self.step.valueChanged.connect(self.refresh)
        self.grid.currentIndexChanged.connect(self.refresh)
        self.mode.currentIndexChanged.connect(self.refresh)
        self.no_tvg.toggled.connect(self.refresh)
        self.back.clicked.connect(lambda: self._page(-1))
        self.next.clicked.connect(lambda: self._page(1))
        self.reset.clicked.connect(self._home)
        state.resultsChanged.connect(self.set_results)

    @Slot(object)
    def set_results(self, results: Results | None) -> None:
        if results is not None and self.results is not None and results.ping is self.results.ping:
            self.results = results          # an image was added; the raw data is the same
            return
        self.results = results
        self._cache = {}                    # a new one, because a job may still fill the old one
        if results is not None:
            self.first.setMaximum(results.ping.num_elements - 1)
        self.refresh()

    def channels(self) -> list[int]:
        if self.results is None:
            return []
        n = LAYOUTS[self.grid.currentText()] ** 2
        picked = self.first.value() + self.step.value() * np.arange(n)
        return picked[picked < self.results.ping.num_elements].tolist()

    def _page(self, sign: int) -> None:
        n = LAYOUTS[self.grid.currentText()] ** 2
        self.first.setValue(self.first.value() + sign * n * self.step.value())

    @Slot()
    def refresh(self, *_) -> None:
        self.stack.setCurrentIndex(0 if self.results is None else 1)
        for w in (self.back, self.next, self.reset):
            w.setEnabled(self.results is not None)
        if self.results is None:
            return
        ping, mode, raw, cache = self.results.ping, self.mode.currentData(), self.no_tvg.isChecked(), self._cache
        channels = self.channels()

        def work() -> tuple[str, list[Panel]]:
            out = []
            for ch in channels:
                key = (id(ping), ch, mode, raw)
                if key not in cache:
                    cache[key] = analyze(ping, ch, mode, raw)
                out.append(cache[key])
            for old in list(cache)[:-CACHED_PANELS]:
                del cache[old]
            return mode, out

        self.job.submit(work)

    @Slot(object)
    def _draw(self, data: tuple[str, list[Panel]]) -> None:
        """Update the plots in place when only the channels changed, which keeps the user's zoom."""
        mode, panels = data
        layout = (mode, self.grid.currentText(), len(panels), id(self.results.ping), self.no_tvg.isChecked())
        fresh = layout != self._layout
        if fresh:
            self._layout = layout
            self._build(mode, len(panels))
        top = max((float(p.image.max()) for p in panels if p.image is not None), default=0.0)
        truth = self.results.ping.truth
        for w, item, p in zip(self.plots, self.items, panels):
            title = tr("Channel {n} (dead)", n=p.channel) if p.channel in truth.dead_channels else \
                tr("Channel {n} (extra noise)", n=p.channel) if p.channel in truth.noisy_channels else \
                tr("Channel {n}", n=p.channel)
            w.setTitle(title, color=theme.TEXT, size="9pt")
            if p.image is None:
                item.setData(p.x, p.y)
            else:
                item.setImage(p.image, autoLevels=False, levels=(top - SPECTROGRAM_RANGE_DB, top))
                dt, df = p.x[1] - p.x[0], p.y[1] - p.y[0]
                item.setRect(QRectF(p.x[0] - dt / 2, p.y[0] - df / 2, dt * p.x.size, df * p.y.size))
        if fresh:
            self._home()

    def _build(self, mode: str, count: int) -> None:
        side = LAYOUTS[self.grid.currentText()]
        self.canvas.clear()
        self.plots, self.items = [], []
        left, bottom = {"Waveform": (tr("Voltage (V)"), tr("Time (ms)")),
                        "Spectrum": (tr("Density (dB re 1 V\u00b2/Hz)"), tr("Frequency (kHz)")),
                        "Spectrogram": (tr("Frequency (kHz)"), tr("Time (ms)"))}[mode]
        for i in range(count):
            w = self.canvas.addPlot(row=i // side, col=i % side)
            w.showGrid(x=True, y=True, alpha=0.15)
            for axis in ("left", "bottom"):
                w.getAxis(axis).enableAutoSIPrefix(False)
            if mode == "Spectrogram":
                item = pg.ImageItem()
                item.setColorMap(theme.colormaps()["Viridis"])
                w.addItem(item)
            else:
                # Drawn as the smallest and largest sample per pixel, so short peaks never vanish.
                w.setDownsampling(auto=True, mode="peak")
                w.setClipToView(True)
                item = w.plot(pen=theme.pen(theme.TRACE))
                if mode == "Spectrum":
                    f0, half = self._band()
                    w.addItem(pg.LinearRegionItem((f0 - half, f0 + half), movable=False, pen=theme.pen(theme.BORDER),
                                                  brush=pg.mkBrush(11, 99, 206, 22)))
            if i % side == 0:                                # inner plots share the outer titles
                w.setLabel("left", left)
            if i // side == (count - 1) // side:
                w.setLabel("bottom", bottom)
            if self.plots:
                w.setXLink(self.plots[0])
                w.setYLink(self.plots[0])
            self.plots.append(w)
            self.items.append(item)

    def _band(self) -> tuple[float, float]:
        w = self.results.cfg.waveform
        return w.center_frequency_hz / 1e3, max(w.effective_bandwidth_hz / 2e3, 0.5)

    @Slot()
    def _home(self) -> None:
        if not self.plots:
            return
        p = self.plots[0]
        mode = self.mode.currentData()
        if mode == "Spectrogram":
            f0, half = self._band()
            p.setYRange(max(0, f0 - 4 * half), f0 + 4 * half, padding=0)
            p.enableAutoRange(axis="x")
        else:
            p.enableAutoRange()
