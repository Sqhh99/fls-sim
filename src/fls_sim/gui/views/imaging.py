"""Sonar image with ground truth, results per target and the golden reference checks."""

from __future__ import annotations

from dataclasses import dataclass, replace

import numpy as np
import pyqtgraph as pg
from PySide6 import QtWidgets
from PySide6.QtCore import QRectF, Qt, QTimer, Slot

from ...core.api import SonarImage, VerificationReport, image_coordinates, scan_convert
from .. import theme
from ..i18n import tr, tr_message
from ..state import AppState, Results
from ..workers import LatestJob
from .common import caption

CARTESIAN, POLAR = "Sector", "Range-bearing"
RECEIVED, STRENGTH = "Received level", "Apparent target strength"
GRID_WIDTH = 1100
BEARING_TICKS = (-80, -60, -45, -30, -15, 0, 15, 30, 45, 60, 80)


class _BearingAxis(pg.AxisItem):
    """Axis in sine of bearing, where beams are evenly spaced, labeled in degrees."""

    def tickValues(self, low, high, size):
        at = [float(np.sin(np.radians(b))) for b in BEARING_TICKS]
        return [(0.25, [q for q in at if low <= q <= high])]

    def tickStrings(self, values, scale, spacing):
        return [f"{np.degrees(np.arcsin(np.clip(v, -1, 1))):.0f}" for v in values]


@dataclass(frozen=True)
class Display:
    """Image prepared for drawing. Peaks are kept when rows are merged, so small targets stay visible."""

    levels: dict[int, np.ndarray]      # merged rows -> (rows, beams) dB re 1 uPa
    grid: np.ndarray                   # sector image, NaN outside
    grid_range: np.ndarray             # range of every sector pixel, m
    forward: np.ndarray
    starboard: np.ndarray


def merge_rows(level: np.ndarray, k: int) -> np.ndarray:
    """Largest value of every ``k`` rows; the last group may be shorter."""
    return np.maximum.reduceat(level, np.arange(0, level.shape[0], k), axis=0) if k > 1 else level


def prepare_display(image: SonarImage) -> Display:
    level = image.level_db().astype(np.float32)
    levels = {k: merge_rows(level, k) for k in (1, 2, 4, 8, 16) if k == 1 or level.shape[0] // k >= 200}
    r, u = image.range_m, image.sin_bearing
    pixel = r[-1] * (u[-1] - u[0]) / GRID_WIDTH
    k = max(1, int(pixel / (r[1] - r[0])))
    k = min(k, max(1, r.size // 50))
    coarse = merge_rows(level, k)
    centers = r[0] + (np.arange(coarse.shape[0]) * k + (k - 1) / 2) * (r[1] - r[0])
    grid, x, y = scan_convert(replace(image, range_m=centers), GRID_WIDTH, values=coarse)
    return Display(levels, grid.astype(np.float32), np.hypot(x[:, None], y[None]).astype(np.float32), x, y)


def check_cells(c) -> tuple[str, str, str, str, str]:
    """Result, name, measured value, expected value or limit, and note of one check."""
    limit = {"at_most": tr("at most {limit}", limit=f"{c.limit:g}"), "at_least": tr("at least {limit}", limit=f"{c.limit:g}")
             }.get(c.rule, f"{c.expected:.4g} \u00b1 {c.limit:g}")
    unit = tr(c.unit.replace("uPa", "\u03bcPa").replace("^2", "\u00b2").replace("deg", "\u00b0"))
    measured = f"{c.measured:.4g}"
    if c.rule == "within" and c.limit > 0:           # digits that suit the limit
        digits = int(np.clip(2 - np.floor(np.log10(c.limit)), 0, 6))
        measured = f"{round(c.measured, digits) + 0.0:.{digits}f}"      # + 0.0 turns -0 into 0
        limit = f"{c.expected:.{digits}f} \u00b1 {c.limit:.3g}"
    return (tr("Pass") if c.passed else tr("Fail"), tr_message(c.name).replace(" deg", "\u00b0"),
            f"{measured} {unit}".strip(), limit, tr_message(c.note))


class ImagingView(QtWidgets.QWidget):
    def __init__(self, state: AppState, parent=None):
        super().__init__(parent)
        self.state, self.results, self.display = state, None, None
        self._factor = 1
        self.maps = theme.colormaps()
        self._build_plot()
        self._build_controls()
        self._build_tables()
        upper = QtWidgets.QWidget()
        row = QtWidgets.QHBoxLayout(upper)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        row.addWidget(self.stack, 1)
        row.addWidget(self.controls)
        split = QtWidgets.QSplitter(Qt.Orientation.Vertical)
        split.addWidget(upper)
        split.addWidget(self.tabs)
        split.setStretchFactor(0, 4)
        split.setStretchFactor(1, 1)
        split.setSizes([500, 240])
        col = QtWidgets.QVBoxLayout(self)
        col.setContentsMargins(0, 0, 0, 0)
        col.addWidget(split)

        self.job = LatestJob(self)
        self.job.done.connect(self._on_display)
        self.lod = QTimer(self, singleShot=True, interval=60)
        self.lod.timeout.connect(self._update_detail)
        state.resultsChanged.connect(self.set_results)
        state.reportChanged.connect(self.show_report)
        self.set_results(None)

    # ------------------------------------------------------------------ construction

    def _build_plot(self) -> None:
        self.canvas = pg.GraphicsLayoutWidget()
        self.axis = _BearingAxis("bottom")
        self.plain_axis = pg.AxisItem("bottom")
        self.plot = self.canvas.addPlot(axisItems={"bottom": self.plain_axis})
        for side in ("left", "bottom"):
            self.plot.getAxis(side).enableAutoSIPrefix(False)
        self.image = pg.ImageItem()
        self.plot.addItem(self.image)
        self.bar = pg.ColorBarItem(values=(0, 1), colorMap=self.maps["Viridis"], interactive=False, width=14)
        self.bar.setImageItem(self.image, insert_in=self.plot)
        self.overlays: list = []
        self.plot.sigRangeChanged.connect(lambda *_: self.lod.start())
        self.canvas.scene().sigMouseMoved.connect(self._hover)
        self.empty = QtWidgets.QLabel()
        self.empty.setObjectName("muted")
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty.setWordWrap(True)
        self.stack = QtWidgets.QStackedWidget()
        self.stack.addWidget(self.empty)
        self.stack.addWidget(self.canvas)

    def _build_controls(self) -> None:
        inner = QtWidgets.QWidget()
        inner.setObjectName("surface")
        col = QtWidgets.QVBoxLayout(inner)
        col.setContentsMargins(12, 12, 12, 12)
        col.setSpacing(5)

        def combo(name: str, items) -> QtWidgets.QComboBox:
            q = QtWidgets.QComboBox()
            for item in items:
                q.addItem(tr(item), item)
            q.setAccessibleName(name)
            col.addWidget(caption(name))
            col.addWidget(q)
            col.addSpacing(6)
            return q

        self.view = combo(tr("View"), (CARTESIAN, POLAR))
        self.scale = combo(tr("Color shows"), (STRENGTH, RECEIVED))
        self.scale.setToolTip(tr("Apparent target strength removes source level, spreading and absorption,\n"
                                 "so a point target shows its own target strength at any range."))
        self.cmap = combo(tr("Color map"), self.maps)

        def slider(name: str, low: int, high: int, value: int) -> tuple[QtWidgets.QSlider, QtWidgets.QLabel]:
            head = QtWidgets.QHBoxLayout()
            read = QtWidgets.QLabel()
            head.addWidget(caption(name))
            head.addStretch(1)
            head.addWidget(read)
            q = QtWidgets.QSlider(Qt.Orientation.Horizontal)
            q.setRange(low, high)
            q.setValue(value)
            q.setAccessibleName(name)
            col.addLayout(head)
            col.addWidget(q)
            col.addSpacing(6)
            return q, read

        self.span, self.span_text = slider(tr("Dynamic range"), 10, 100, 50)
        self.top, self.top_text = slider(tr("Brightest level"), -150, 250, 0)
        self.auto = QtWidgets.QPushButton(tr("Auto level"))
        col.addWidget(self.auto)
        col.addSpacing(8)
        self.show_truth = QtWidgets.QCheckBox(tr("Ground truth"))
        self.show_shadow = QtWidgets.QCheckBox(tr("Predicted shadows"))
        self.show_peaks = QtWidgets.QCheckBox(tr("Measured peaks"))
        for q in (self.show_truth, self.show_shadow, self.show_peaks):
            q.setChecked(q is not self.show_peaks)
            q.toggled.connect(self._draw_overlays)
            col.addWidget(q)
        col.addStretch(1)
        self.readout = QtWidgets.QLabel(" \n \n ")
        self.readout.setObjectName("muted")
        col.addWidget(self.readout)
        self.controls = QtWidgets.QScrollArea()          # scrolls in a low window instead of squeezing
        self.controls.setWidgetResizable(True)
        self.controls.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.controls.setFixedWidth(222)
        self.controls.setWidget(inner)
        self.view.currentIndexChanged.connect(self._draw_image)
        self.scale.currentIndexChanged.connect(self._new_scale)
        self.cmap.currentIndexChanged.connect(self._recolor)
        self.span.valueChanged.connect(self._relevel)
        self.top.valueChanged.connect(self._relevel)
        self.auto.clicked.connect(self._auto_level)

    def _build_tables(self) -> None:
        def table(headers) -> QtWidgets.QTableWidget:
            q = QtWidgets.QTableWidget(0, len(headers))
            q.setHorizontalHeaderLabels([tr(h) for h in headers])
            q.setEditTriggers(QtWidgets.QAbstractItemView.EditTrigger.NoEditTriggers)
            q.verticalHeader().hide()
            q.verticalHeader().setDefaultSectionSize(24)
            q.horizontalHeader().setSectionResizeMode(QtWidgets.QHeaderView.ResizeMode.Stretch)
            q.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
            return q

        self.table = table(("Target", "Range error (mm)", "Bearing error (\u00b0)", "Range PSLR (dB)", "Bearing PSLR (dB)",
                            "Output SNR (dB)", "Theory (dB)", "Delta (dB)"))
        self.table.setAccessibleName(tr("Results per target"))
        self.table.horizontalHeader().setMinimumSectionSize(122)     # scroll sideways before titles are cut
        self.note = QtWidgets.QLabel()
        self.note.setObjectName("muted")
        self.note.setWordWrap(True)
        self.note.setContentsMargins(8, 4, 8, 6)
        first = QtWidgets.QWidget()
        col = QtWidgets.QVBoxLayout(first)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(0)
        col.addWidget(self.table, 1)
        col.addWidget(self.note)
        self.checks = table(("Result", "Check", "Measured", "Expected or limit", "Note"))
        self.checks.setAccessibleName(tr("Golden reference checks"))
        head = self.checks.horizontalHeader()
        for i, mode in enumerate(("ResizeToContents", "Stretch", "ResizeToContents", "ResizeToContents", "Stretch")):
            head.setSectionResizeMode(i, getattr(QtWidgets.QHeaderView.ResizeMode, mode))
        self.checks_note = QtWidgets.QLabel(tr("Choose Verify, Golden reference checks to test this array and pulse against theory."))
        self.checks_note.setObjectName("muted")
        self.checks_note.setWordWrap(True)
        self.checks_note.setContentsMargins(8, 4, 8, 6)
        second = QtWidgets.QWidget()
        col = QtWidgets.QVBoxLayout(second)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(0)
        col.addWidget(self.checks, 1)
        col.addWidget(self.checks_note)
        self.tabs = QtWidgets.QTabWidget()
        self.tabs.addTab(first, tr("Targets in this image"))
        self.tabs.addTab(second, tr("Golden reference checks"))

    # ------------------------------------------------------------------ data

    @Slot(object)
    def set_results(self, results: Results | None) -> None:
        self.results, self.display = results, None
        has = results is not None and results.image is not None
        self.empty.setText(tr("Press Verify to form the sonar image of this ping and measure its targets.") if results else
                           tr("Press Verify to simulate a ping, form its sonar image and compare it with ground truth."))
        self.stack.setCurrentIndex(0)
        self.controls.setEnabled(has)
        self._fill_table()
        if has:
            image = results.image
            self.job.submit(lambda: (image, prepare_display(image)))

    @Slot(object)
    def _on_display(self, data: tuple[SonarImage, Display]) -> None:
        image, display = data
        if self.results is None or self.results.image is not image:
            return
        self.display = display
        self.stack.setCurrentIndex(1)
        self._auto_level()
        self._draw_image()

    def _offset(self, r: np.ndarray) -> np.ndarray | float:
        """dB added to the received level for the chosen color scale."""
        if self.scale.currentData() == RECEIVED:
            return 0.0
        alpha = self.results.ping.truth.absorption_db_per_km / 1e3
        r = np.maximum(r, 0.1)
        return (40 * np.log10(r) + 2 * alpha * r - self.results.cfg.transmitter.source_level_db).astype(np.float32)

    def _rows(self, k: int) -> np.ndarray:
        r = self.results.image.range_m
        n = self.display.levels[k].shape[0]
        return r[0] + (np.arange(n) * k + (k - 1) / 2) * (r[1] - r[0])

    @Slot()
    def _auto_level(self) -> None:
        if self.display is None:
            return
        k = max(self.display.levels)
        v = self.display.levels[k] + np.reshape(self._offset(self._rows(k)), (-1, 1))
        self.top.setValue(int(np.ceil(np.nanmax(v))))
        self._relevel()

    @Slot()
    def _new_scale(self, *_) -> None:
        if self.display is not None:
            self._auto_level()
            self._draw_image()

    def _limits(self) -> tuple[float, float]:
        return self.top.value() - self.span.value(), self.top.value()

    @Slot()
    def _relevel(self, *_) -> None:
        self.span_text.setText(f"{self.span.value()} dB")
        self.top_text.setText(f"{self.top.value()} dB")
        self.bar.setLevels(self._limits())

    @Slot()
    def _recolor(self, *_) -> None:
        self.bar.setColorMap(self.maps[self.cmap.currentData()])

    # ------------------------------------------------------------------ drawing

    @property
    def cartesian(self) -> bool:
        return self.view.currentData() == CARTESIAN

    @Slot()
    def _draw_image(self, *_) -> None:
        if self.display is None:
            return
        d, r = self.display, self.results.image.range_m
        label = tr("Apparent target strength (dB re 1 m\u00b2)") if self.scale.currentData() == STRENGTH else \
            tr("Received level (dB re 1 \u03bcPa)")
        self.bar.getAxis("left").setLabel(label)
        self.bar.getAxis("left").enableAutoSIPrefix(False)
        if self.cartesian:
            self.plot.setAxisItems({"bottom": self.plain_axis})
            self.image.setImage(d.grid + self._offset(d.grid_range), autoLevels=False, levels=self._limits())
            dx, dy = d.starboard[1] - d.starboard[0], d.forward[1] - d.forward[0]
            self.image.setRect(QRectF(d.starboard[0] - dx / 2, d.forward[0] - dy / 2, dx * d.starboard.size,
                                      dy * d.forward.size))
            self.plot.setLabel("bottom", tr("Starboard (m)"))
            self.plot.setLabel("left", tr("Forward (m)"))
        else:
            self.plot.setAxisItems({"bottom": self.axis})
            self._factor = 0
            self.plot.setLabel("bottom", tr("Bearing (\u00b0)"))
            self.plot.setLabel("left", tr("Range (m)"))
        self.plot.getAxis("bottom").enableAutoSIPrefix(False)
        self.plot.setAspectLocked(self.cartesian)
        self.plot.disableAutoRange()
        if self.cartesian:
            self.plot.setRange(xRange=(d.starboard[0], d.starboard[-1]), yRange=(d.forward[0], d.forward[-1]), padding=0.02)
        else:
            u = self.results.image.sin_bearing
            self.plot.setRange(xRange=(u[0], u[-1]), yRange=(r[0], r[-1]), padding=0.01)
            self._update_detail()
        self._draw_overlays()

    @Slot()
    def _update_detail(self) -> None:
        """Use finer rows as the user zooms into the range-bearing view."""
        if self.display is None or self.cartesian:
            return
        r, u = self.results.image.range_m, self.results.image.sin_bearing
        low, high = self.plot.viewRange()[1]
        rows = (high - low) / (r[1] - r[0])
        want = rows / max(200.0, self.plot.vb.height())
        k = max([q for q in self.display.levels if q <= max(want, 1)], default=1)
        if k == self._factor:
            return
        self._factor = k
        v = self.display.levels[k] + np.reshape(self._offset(self._rows(k)), (-1, 1))
        self.image.setImage(v, autoLevels=False, levels=self._limits())
        du, step = u[1] - u[0], r[1] - r[0]
        self.image.setRect(QRectF(u[0] - du / 2, r[0] - step / 2, du * u.size, step * k * v.shape[0]))

    def _place(self, r, u) -> tuple[np.ndarray, np.ndarray]:
        """Plot coordinates of points at range r and sine of bearing u."""
        r, u = np.asarray(r, float), np.asarray(u, float)
        return (r * u, r * np.sqrt(np.maximum(1 - u * u, 0))) if self.cartesian else (u, r)

    @Slot()
    def _draw_overlays(self, *_) -> None:
        for q in self.overlays:
            self.plot.removeItem(q)
        self.overlays = []
        if self.display is None:
            return
        cfg, truth = self.results.cfg, self.results.ping.truth

        def add(item) -> None:
            item.setZValue(10)
            self.plot.addItem(item, ignoreBounds=True)
            self.overlays.append(item)

        if self.show_shadow.isChecked():
            for t in truth.targets:
                if len(t.shadow_outline_ne_m) > 2:
                    ne = np.array(t.shadow_outline_ne_m)
                    pts = np.column_stack([ne, np.full(len(ne), cfg.environment.water_depth_m)])
                    x, y = self._place(*image_coordinates(cfg, np.concatenate([pts, pts[:1]])))
                    add(pg.PlotCurveItem(x, y, pen=theme.pen("#ffffff", 1.5, dash=True)))
        shown = [t for t in truth.targets if t.in_record]
        if self.show_truth.isChecked() and shown:
            x, y = self._place([t.image_range_m + t.doppler_range_shift_m for t in shown],
                               [np.sin(np.radians(t.image_cone_deg)) for t in shown])
            add(pg.ScatterPlotItem(x, y, size=18, brush=None, pen=pg.mkPen("#ffffff", width=3.5)))
            add(pg.ScatterPlotItem(x, y, size=18, brush=None, pen=pg.mkPen("#e5484d", width=1.8)))
            for t, a, b in zip(shown, x, y):
                q = pg.TextItem(t.id, color="#ffffff", anchor=(-0.35, 0.5), fill=pg.mkBrush(20, 24, 30, 170))
                q.setPos(float(a), float(b))
                add(q)
        if self.show_peaks.isChecked() and self.results.measurements:
            m = [q.target for q in self.results.measurements]
            x, y = self._place([q.range_m for q in m], [np.sin(np.radians(q.bearing_deg)) for q in m])
            add(pg.ScatterPlotItem(x, y, size=12, symbol="+", brush=pg.mkBrush("#ffffff"), pen=pg.mkPen("#ffffff")))

    def _hover(self, pos) -> None:
        if self.display is None or not self.plot.vb.sceneBoundingRect().contains(pos):
            self.readout.setText(" \n \n ")
            return
        p = self.plot.vb.mapSceneToView(pos)
        r, u = (float(np.hypot(p.x(), p.y())), p.x() / max(np.hypot(p.x(), p.y()), 1e-9)) if self.cartesian else (
            p.y(), p.x())
        im = self.results.image
        i = int(round((r - im.range_m[0]) / (im.range_m[1] - im.range_m[0])))
        j = int(round((u - im.sin_bearing[0]) / (im.sin_bearing[1] - im.sin_bearing[0])))
        if (self.cartesian and p.y() < 0) or not (0 <= i < im.range_m.size and 0 <= j < im.sin_bearing.size):
            self.readout.setText(" \n \n ")
            return
        v = float(self.display.levels[1][i, j] + np.ravel(self._offset(np.array([r])))[0])
        self.readout.setText(tr("Range {r:.2f} m\nBearing {b:.2f}\u00b0\nLevel {v:.1f} dB", r=r,
                                b=np.degrees(np.arcsin(u)), v=v))

    # ------------------------------------------------------------------ tables

    def _fill_table(self) -> None:
        rows = list(self.results.measurements) if self.results else []
        self.table.setRowCount(len(rows))
        spread = {t.id for t in self.results.cfg.targets if t.echo_model == "highlights"} if self.results else set()
        for i, m in enumerate(rows):
            t = m.target
            # Sidelobes are only defined for a single point.
            side = ("nan", "nan") if t.id in spread else (
                tr("{value:.1f}  (theory {theory:.1f})", value=t.range_pslr_db, theory=t.range_pslr_theory_db),
                tr("{value:.1f}  (theory {theory:.1f})", value=t.bearing_pslr_db, theory=t.bearing_pslr_theory_db))
            cells = (t.id, f"{1e3 * t.range_error_m:+.1f}", f"{t.bearing_error_deg:+.3f}", *side, f"{m.snr_db:.1f}",
                     f"{m.snr_theory_db:.1f}", f"{m.snr_delta_db:+.1f}")
            for j, v in enumerate(cells):
                q = QtWidgets.QTableWidgetItem(v.replace("inf", "\u221e").replace("nan", "\u2013"))
                q.setTextAlignment((Qt.AlignmentFlag.AlignLeft if j == 0 else Qt.AlignmentFlag.AlignRight)
                                   | Qt.AlignmentFlag.AlignVCenter)
                self.table.setItem(i, j, q)
        notes = []
        if self.results and self.results.image is not None:
            cfg = self.results.cfg
            if cfg.reverberation.enabled:
                notes.append(tr("Seafloor reverberation counts as background here, so SNR lies below the noise-only theory. "
                             "Golden reference checks compare the two without reverberation."))
            if any(t.echo_model == "highlights" for t in cfg.targets):
                notes.append(tr("Highlight targets are spread out: their peak can lie away from the center, "
                             "and sidelobes are not defined for them."))
            done = {m.target.id for m in rows}
            left = [t.id for t in self.results.ping.truth.targets if t.id not in done]
            if left:
                notes.append(tr("Not measured because hidden or beyond the record: {names}.", names=", ".join(left)))
        self.note.setText(" ".join(notes))
        self.note.setVisible(bool(notes))

    @Slot(object)
    def show_report(self, report: VerificationReport) -> None:
        self.checks.setRowCount(len(report.checks))
        for i, c in enumerate(report.checks):
            for j, v in enumerate(check_cells(c)):
                q = QtWidgets.QTableWidgetItem(v)
                if j == 0:
                    q.setForeground(pg.mkBrush(theme.GOOD if c.passed else theme.BAD))
                self.checks.setItem(i, j, q)
        good = sum(c.passed for c in report.checks)
        self.checks_note.setText(tr("{good} of {total} checks passed for {scenario}. "
                                    "This scene uses your array, pulse, water and receiver with one ideal target.",
                                    good=good, total=len(report.checks), scenario=report.info.get("scenario", "")))
        self.tabs.setCurrentIndex(1)


__all__ = ["ImagingView", "check_cells", "prepare_display"]
