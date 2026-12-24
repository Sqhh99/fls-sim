"""Images of the same ping from several beamformers, side by side, as cuts and as numbers."""

from __future__ import annotations

import math

import numpy as np
import pyqtgraph as pg
from PySide6 import QtCore, QtWidgets
from PySide6.QtCore import QRectF, Qt, Signal, Slot

from ...core.api import ALGORITHMS, FAMILIES, PingResult, SimConfig
from ...core.config.models import BeamformerConfig
from .. import theme
from ..display import strength_offset
from ..i18n import tr
from ..panels.form import ModelForm, Path
from ..state import AppState, Results
from ..tasks import Compared
from .common import caption, plot
from .imaging import BearingAxis

ROOT: Path = ("imaging", "beamformer")
DEFAULT = ("das", "shaded", "cf", "dmas", "mvdr", "iaa")
OWN_PEAK, COMMON = "Own peak", "Common level"
COLUMNS = ("Algorithm", "Time (s)", "Level error (dB)", "Range error (mm)", "Bearing error (\u00b0)", "Range width (mm)",
           "Bearing width (\u00b0)", "Highest sidelobe (dB)", "Contrast (dB)", "Shadow contrast (dB)")
TIPS = ("", "Time of the beamformer alone, without the matched filter", "Peak against the true echo level",
        "Peak against the true range", "Peak against the true bearing", "Full width at half amplitude (-6 dB)",
        "Full width at half amplitude (-6 dB)", "Highest value at the same range outside the main lobe; other echoes count too",
        "Peak over the median around the target", "Seafloor beside the shadow over seafloor in the shadow")
FLOOR_DB = -80.0


def settings_key(cfg: SimConfig, method: str) -> tuple:
    """Everything that changes the image of ``method``, apart from the ping itself."""
    data = cfg.imaging.model_dump()
    bf = data.pop("beamformer")
    return repr(data), tuple(bf[p] for p in ALGORITHMS[method].params)


class AlgorithmForm(ModelForm):
    """The parameters of one algorithm."""

    def __init__(self, parent=None):
        self.key = "das"
        super().__init__(BeamformerConfig, ROOT, skip=("method",), parent=parent)

    def show_for(self, key: str) -> None:
        self.key = key
        self.refresh_visibility()

    def refresh_visibility(self) -> None:
        for path, (_, row) in self._rows.items():
            on = path[-1] in ALGORITHMS[self.key].params
            if path[-1] == "shaded_sll_db":
                on = on and self.editors[(*ROOT, "shaded_window")].get() in ("taylor", "chebyshev")
            self._form.setRowVisible(row, on)


class _Number(QtWidgets.QTableWidgetItem):
    """Cell that sorts by value, with empty cells last."""

    def __init__(self, text: str, value: float):
        super().__init__(text)
        self.value = value if value == value else float("inf")

    def __lt__(self, other) -> bool:
        return self.value < getattr(other, "value", float("inf"))


class CompareView(QtWidgets.QWidget):
    imageReady = Signal(object)          # Compared, may be emitted from any thread
    runRequested = Signal()
    matlabRequested = Signal()
    parameterEdited = Signal(tuple, object)

    def __init__(self, state: AppState, parent=None):
        super().__init__(parent)
        self.state = state
        self.items: dict[str, Compared] = {}
        self.source: Results | None = None     # the newest ping, from the last run or from the images themselves
        self.current = "das"
        self.colors: dict[str, str] = {}       # an algorithm keeps its color while it is shown
        self.only: str | None = None           # algorithm enlarged by a double click
        self.maps = theme.colormaps()
        self._plots: dict[str, tuple[pg.PlotItem, pg.ImageItem]] = {}
        self._across = 1
        self._zoom: tuple | None = None        # x and y range chosen by the user, None for the whole image
        self._fit = QtCore.QTimer(self, singleShot=True, interval=0)
        self._fit.timeout.connect(self._apply_zoom)
        self._redraw = QtCore.QTimer(self, singleShot=True, interval=30)
        self._redraw.timeout.connect(self.draw)

        split = QtWidgets.QSplitter(Qt.Orientation.Horizontal)
        split.addWidget(self._build_choice())
        split.addWidget(self._build_results())
        split.setStretchFactor(1, 1)
        split.setSizes([300, 800])
        split.setChildrenCollapsible(False)
        col = QtWidgets.QVBoxLayout(self)
        col.setContentsMargins(0, 0, 0, 0)
        col.addWidget(split)
        self.imageReady.connect(self.add)
        state.configChanged.connect(self._config_changed)
        state.resultsChanged.connect(self._results_changed)
        self._config_changed(state.cfg)
        self.tree.setCurrentItem(self.nodes["das"])
        self.draw()

    # ------------------------------------------------------------------ construction

    def _build_choice(self) -> QtWidgets.QWidget:
        self.tree = QtWidgets.QTreeWidget()
        self.tree.setHeaderHidden(True)
        self.tree.setColumnCount(2)
        self.tree.setAccessibleName(tr("Algorithms"))
        self.tree.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
        self.tree.header().setStretchLastSection(False)
        self.tree.header().setSectionResizeMode(0, QtWidgets.QHeaderView.ResizeMode.Stretch)
        self.tree.header().setSectionResizeMode(1, QtWidgets.QHeaderView.ResizeMode.ResizeToContents)
        self.nodes: dict[str, QtWidgets.QTreeWidgetItem] = {}
        for family in FAMILIES:
            head = QtWidgets.QTreeWidgetItem(self.tree, [tr(family)])
            head.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsAutoTristate)
            font = head.font(0)
            font.setBold(True)
            head.setFont(0, font)
            for a in ALGORITHMS.values():
                if a.family == family:
                    node = QtWidgets.QTreeWidgetItem(head, [tr(a.name, "choice")])
                    node.setData(0, Qt.ItemDataRole.UserRole, a.key)
                    node.setToolTip(0, tr(a.summary))
                    node.setCheckState(0, Qt.CheckState.Checked if a.key in DEFAULT else Qt.CheckState.Unchecked)
                    self.nodes[a.key] = node
            head.setExpanded(True)
        self.tree.currentItemChanged.connect(self._selected)
        self.tree.itemChanged.connect(lambda *_: self._redraw.start())

        self.title = QtWidgets.QLabel()
        self.title.setObjectName("subheading")
        self.summary = caption("")
        self.summary.setWordWrap(True)
        self.form = AlgorithmForm()
        self.form.edited.connect(self.parameterEdited)
        self.no_params = caption(tr("No parameters."))
        self.use = QtWidgets.QPushButton(tr("Use in Imaging tab"))
        self.use.setToolTip(tr("Make this the algorithm of the configuration, used by Verify"))
        self.use.clicked.connect(lambda: self.parameterEdited.emit((*ROOT, "method"), self.current))
        lower = QtWidgets.QWidget()
        lower.setObjectName("surface")
        col = QtWidgets.QVBoxLayout(lower)
        col.setContentsMargins(0, 4, 0, 8)
        for w in (self.title, self.summary, self.no_params):
            w.setContentsMargins(14, 0, 14, 0)
            col.addWidget(w)
        col.addWidget(self.form)
        row = QtWidgets.QHBoxLayout()
        row.setContentsMargins(14, 0, 14, 0)
        row.addWidget(self.use)
        row.addStretch(1)
        col.addLayout(row)
        col.addStretch(1)
        area = QtWidgets.QScrollArea()
        area.setWidgetResizable(True)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        area.setWidget(lower)
        split = QtWidgets.QSplitter(Qt.Orientation.Vertical)
        split.addWidget(self.tree)
        split.addWidget(area)
        split.setSizes([420, 260])
        split.setChildrenCollapsible(False)

        self.start = QtWidgets.QPushButton(tr("Compare"))
        self.start.setObjectName("primary")
        self.start.clicked.connect(self.runRequested)
        self.matlab = QtWidgets.QPushButton(tr("MATLAB code..."))
        self.matlab.setToolTip(tr("Write the algorithms as MATLAB files together with the data of this ping"))
        self.matlab.clicked.connect(self.matlabRequested)
        buttons = QtWidgets.QHBoxLayout()
        buttons.setContentsMargins(10, 8, 10, 8)
        buttons.setSpacing(6)
        buttons.addWidget(self.start)
        buttons.addWidget(self.matlab)
        side = QtWidgets.QWidget()
        side.setMinimumWidth(250)
        col = QtWidgets.QVBoxLayout(side)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(0)
        col.addLayout(buttons)
        col.addWidget(split, 1)
        return side

    def _build_results(self) -> QtWidgets.QWidget:
        def combo(name: str, items=()) -> QtWidgets.QComboBox:
            q = QtWidgets.QComboBox()
            for item in items:
                q.addItem(tr(item), item)
            q.setAccessibleName(name)
            row = bar.rowCount() if bar.count() % 5 == 0 else bar.rowCount() - 1        # two pairs in a row
            col = bar.count() % 5
            bar.addWidget(caption(name), row, col)
            bar.addWidget(q, row, col + 1)
            if col == 2:
                bar.addItem(QtWidgets.QSpacerItem(0, 0, QtWidgets.QSizePolicy.Policy.Expanding), row, 4)
            return q

        bar = QtWidgets.QGridLayout()
        bar.setContentsMargins(10, 8, 10, 6)
        bar.setHorizontalSpacing(8)
        bar.setVerticalSpacing(6)
        self.target = combo(tr("Target"))
        self.target.setMinimumWidth(90)
        self.reference = combo(tr("Brightest is"), (OWN_PEAK, COMMON))
        self.cmap = combo(tr("Color map"), self.maps)
        self.span = QtWidgets.QSlider(Qt.Orientation.Horizontal)
        self.span.setRange(10, 100)
        self.span.setValue(50)
        self.span.setMinimumWidth(80)
        self.span.setAccessibleName(tr("Dynamic range"))
        self.span_text = QtWidgets.QLabel()
        level = QtWidgets.QHBoxLayout()
        level.addWidget(self.span)
        level.addWidget(self.span_text)
        row = bar.rowCount() - 1
        bar.addWidget(caption(tr("Dynamic range")), row, 2)
        bar.addLayout(level, row, 3)

        self.canvas = pg.GraphicsLayoutWidget()
        self.canvas.scene().sigMouseClicked.connect(self._clicked)
        self.canvas.scene().sigMouseMoved.connect(self._hover)
        self.bearing_cut = plot(tr("Across bearing, at the range of the peak"), tr("Relative to the peak (dB)"),
                                tr("Bearing (\u00b0)"))
        self.bearing_cut.setAxisItems({"bottom": BearingAxis("bottom")})
        self.bearing_cut.setLabel("bottom", tr("Bearing (\u00b0)"))
        self.bearing_cut.getAxis("bottom").enableAutoSIPrefix(False)
        self.range_cut = plot(tr("Along range, at the bearing of the peak"), tr("Relative to the peak (dB)"), tr("Range (m)"))
        self.legend = QtWidgets.QLabel()
        self.legend.setWordWrap(True)
        self.legend.setContentsMargins(12, 6, 12, 2)
        cuts = QtWidgets.QWidget()
        cuts.setObjectName("surface")
        col = QtWidgets.QVBoxLayout(cuts)
        col.setContentsMargins(0, 0, 0, 0)
        col.addWidget(self.legend)
        col.addWidget(self.bearing_cut, 1)
        col.addWidget(self.range_cut, 1)
        self._cross = {}
        for w in (self.bearing_cut, self.range_cut):
            w.scene().sigMouseMoved.connect(lambda pos, w=w: self._cut_hover(w, pos))

        self.table = QtWidgets.QTableWidget(0, len(COLUMNS))
        self.table.setHorizontalHeaderLabels([tr(c) for c in COLUMNS])
        for i, tip in enumerate(TIPS):
            self.table.horizontalHeaderItem(i).setToolTip(tr(tip) if tip else "")
        self.table.setEditTriggers(QtWidgets.QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setAccessibleName(tr("Numbers"))
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(24)
        self.table.horizontalHeader().setSectionResizeMode(QtWidgets.QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setMinimumSectionSize(142)
        self.table.horizontalHeader().setSortIndicator(-1, Qt.SortOrder.AscendingOrder)       # registry order at first
        self.table.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
        self.table.cellClicked.connect(lambda row, _: self.select(self.table.item(row, 0).data(Qt.ItemDataRole.UserRole)))

        self.tabs = QtWidgets.QTabWidget()
        for w, name in ((self.canvas, tr("Images")), (cuts, tr("Cuts")), (self.table, tr("Numbers"))):
            self.tabs.addTab(w, name)
        self.empty = caption(tr("Tick algorithms on the left and press Compare. All of them process the same ping."))
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty.setWordWrap(True)
        self.stack = QtWidgets.QStackedWidget()
        self.stack.addWidget(self.empty)
        self.stack.addWidget(self.tabs)
        self.readout = caption(" ")
        self.readout.setContentsMargins(12, 4, 12, 4)
        self.hint = QtWidgets.QLabel()
        self.hint.setObjectName("stale")
        self.hint.setWordWrap(True)
        self.hint.setContentsMargins(12, 0, 12, 6)
        side = QtWidgets.QWidget()
        side.setObjectName("surface")
        col = QtWidgets.QVBoxLayout(side)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(0)
        col.addLayout(bar)
        col.addWidget(self.stack, 1)
        col.addWidget(self.readout)
        col.addWidget(self.hint)
        self.target.currentIndexChanged.connect(lambda *_: (self._draw_cuts(), self._fill_table()))
        self.reference.currentIndexChanged.connect(self._relevel)
        self.cmap.currentIndexChanged.connect(self._relevel)
        self.span.valueChanged.connect(self._relevel)
        return side

    # ------------------------------------------------------------------ choice

    def checked(self) -> list[str]:
        return [k for k, n in self.nodes.items() if n.checkState(0) == Qt.CheckState.Checked]

    def set_checked(self, keys) -> None:
        for k, n in self.nodes.items():
            n.setCheckState(0, Qt.CheckState.Checked if k in keys else Qt.CheckState.Unchecked)

    def select(self, key: str) -> None:
        self.tree.setCurrentItem(self.nodes[key])

    def _selected(self, node, _old=None) -> None:
        key = node.data(0, Qt.ItemDataRole.UserRole) if node is not None else None
        if key is None:
            return
        self.current = key
        a = ALGORITHMS[key]
        self.title.setText(tr(a.name, "choice"))
        self.summary.setText(tr(a.summary))
        self.form.setVisible(bool(a.params))
        self.no_params.setVisible(not a.params)
        self.form.show_for(key)
        self._draw_cuts()
        self._frame_current()

    def _config_changed(self, cfg: SimConfig) -> None:
        self.form.load(cfg.model_dump(), ())
        self._mark()

    @Slot(object)
    def _results_changed(self, results: Results | None) -> None:
        self.source = results
        self._mark()

    def up_to_date(self, key: str, cfg: SimConfig, ping: PingResult | None) -> bool:
        item = self.items.get(key)
        return item is not None and item.ping is ping and settings_key(item.cfg, key) == settings_key(cfg, key)

    def wanted(self, cfg: SimConfig, ping: PingResult | None) -> list[str]:
        """Ticked algorithms that have no image for these settings yet."""
        return [k for k in self.checked() if not self.up_to_date(k, cfg, ping)]

    def _mark(self) -> None:
        """Show times next to finished algorithms, and which images are from earlier settings."""
        ping = self.source.ping if self.source else None
        blocked = self.tree.blockSignals(True)
        for k, n in self.nodes.items():
            item = self.items.get(k)
            old = item is not None and ping is not None and not self.up_to_date(k, self.state.cfg, ping)
            n.setText(1, "" if item is None else tr("changed") if old else f"{item.image.elapsed_s:.1f} s")
            n.setForeground(1, pg.mkBrush(theme.WARNING if old else theme.MUTED))
        self.tree.blockSignals(blocked)

    # ------------------------------------------------------------------ results

    @Slot(object)
    def add(self, item: Compared) -> None:
        if any(q.ping is not item.ping for q in self.items.values()):
            self.items = {}
        self.items[item.image.method] = item
        if self.source is None or self.source.ping is not item.ping:
            self.source = Results(item.cfg, item.ping)
        self._mark()
        self._redraw.start()

    def shown(self) -> list[str]:
        """Algorithms with an image that are ticked, in registry order."""
        return [k for k in self.checked() if k in self.items]

    @Slot()
    def draw(self) -> None:
        keys = self.shown()
        self.stack.setCurrentIndex(1 if keys else 0)
        for k in [k for k in self.colors if k not in keys]:
            del self.colors[k]
        for k in keys:
            free = [c for c in theme.SERIES if c not in self.colors.values()]
            if k not in self.colors and free:
                self.colors[k] = free[0]
        ids = [m.id for m in self.items[keys[0]].metrics] if keys else []
        if ids != [self.target.itemText(i) for i in range(self.target.count())]:
            blocked = self.target.blockSignals(True)
            self.target.clear()
            self.target.addItems(ids)
            self.target.blockSignals(blocked)
        self.target.setEnabled(bool(ids))
        self._draw_images(keys)
        self._draw_cuts()
        self._fill_table()
        ratio = self.items[keys[0]].beams_per_cell if keys else 9.0
        fine = {"Adaptive and subspace", "Sparse reconstruction"}
        need = bool(ratio < 4) and any(ALGORITHMS[k].family in fine for k in keys)
        self.hint.setVisible(need)
        if need:
            beams = math.ceil(self.items[keys[0]].image.sin_bearing.size * 5 / ratio)
            self.hint.setText(tr("Only {ratio:.1f} beams per resolution cell. Adaptive and sparse methods can miss echoes "
                                 "between beams; {beams} beams or more would show them fully.", ratio=ratio, beams=beams))

    def _draw_images(self, keys: list[str]) -> None:
        if self.only not in keys:
            self.only = None
        self.canvas.clear()
        self._plots = {}
        keys = [self.only] if self.only else keys
        if not keys:
            return
        n = len(keys)
        across = self._across = self._columns(n)
        for i, k in enumerate(keys):
            item = self.items[k]
            p = self.canvas.addPlot(row=i // across, col=i % across)
            p.setTitle(tr(ALGORITHMS[k].name, "choice"), color=theme.TEXT, size="10pt")
            p.setAspectLocked(True)
            p.hideButtons()
            for side in ("left", "bottom"):
                p.getAxis(side).enableAutoSIPrefix(False)
                p.showAxis(side, n <= 6)
            d = item.display
            image = pg.ImageItem(self._values(item), autoLevels=False)
            dx, dy = d.starboard[1] - d.starboard[0], d.forward[1] - d.forward[0]
            image.setRect(QRectF(d.starboard[0] - dx / 2, d.forward[0] - dy / 2, dx * d.starboard.size, dy * d.forward.size))
            p.addItem(image)
            truth = [t for t in item.ping.truth.targets if t.in_record]
            if truth:
                r = np.array([t.image_range_m + t.doppler_range_shift_m for t in truth])
                b = np.radians([t.image_cone_deg for t in truth])
                p.addItem(pg.ScatterPlotItem(r * np.sin(b), r * np.cos(b), size=13, brush=None, pen=pg.mkPen("#e5484d", width=1.4)))
            self._plots[k] = (p, image)
            # By key: a connection that holds the plot itself would keep it and its image alive after the next draw.
            p.vb.sigRangeChangedManually.connect(lambda *_, k=k: self._keep_zoom(k))
            p.disableAutoRange()
        self._relevel()
        self._frame_current()
        self._fit.start()                      # the plots know their size only after the layout ran

    def _columns(self, n: int) -> int:
        """Number of columns that draws a sector, about 1.8 times as wide as high, as large as possible."""
        w, h = max(self.canvas.width(), 1), max(self.canvas.height(), 1)
        extra = 50 if n <= 6 else 26                           # title and axis
        return max(range(1, n + 1), key=lambda k: min(w / k / 1.8, h / -(-n // k) - extra))

    def _keep_zoom(self, key: str) -> None:
        """All images follow the one that the user moves or zooms."""
        self._zoom = tuple(tuple(q) for q in self._plots[key][0].viewRange())
        for k, (q, _) in self._plots.items():
            if k != key:
                q.setRange(xRange=self._zoom[0], yRange=self._zoom[1], padding=0)

    @Slot()
    def _apply_zoom(self) -> None:
        if self._plots and self._columns(len(self._plots)) != self._across:
            self._draw_images(self.shown())
        for k, (p, _) in self._plots.items():
            d = self.items[k].display
            x, y = self._zoom or ((d.starboard[0], d.starboard[-1]), (d.forward[0], d.forward[-1]))
            p.setRange(xRange=x, yRange=y, padding=0 if self._zoom else 0.02)

    def resizeEvent(self, e) -> None:
        super().resizeEvent(e)
        self._fit.start()

    @staticmethod
    def _values(item: Compared) -> np.ndarray:
        """Sector image as apparent target strength, or in its own dB if it shows no level."""
        d = item.display
        return d.grid + strength_offset(item.cfg, item.ping, d.grid_range) if item.image.calibrated else d.grid

    @Slot()
    def _relevel(self, *_) -> None:
        self.span_text.setText(f"{self.span.value()} dB")
        tops = {k: float(np.nanmax(image.image)) for k, (_, image) in self._plots.items()}
        level = [v for k, v in tops.items() if self.items[k].image.calibrated]
        for k, (_, image) in self._plots.items():
            top = max(level) if self.reference.currentData() == COMMON and self.items[k].image.calibrated else tops[k]
            image.setLevels((top - self.span.value(), top))
            image.setColorMap(self.maps[self.cmap.currentData()])

    def _frame_current(self) -> None:
        for k, (p, _) in self._plots.items():
            p.vb.setBorder(pg.mkPen(theme.ACCENT, width=2) if k == self.current and len(self._plots) > 1 else None)

    def _at(self, pos) -> str | None:
        return next((k for k, (p, _) in self._plots.items() if p.sceneBoundingRect().contains(pos)), None)

    def _clicked(self, e) -> None:
        key = self._at(e.scenePos())
        if key is None or e.button() != Qt.MouseButton.LeftButton:
            return
        if e.double():
            self._zoom = None
            self.only = None if self.only else key
            QtCore.QTimer.singleShot(0, self.draw)             # not while the scene handles this click
        self.select(key)

    def _hover(self, pos) -> None:
        key = self._at(pos)
        text = " "
        if key is not None:
            p, im = self._plots[key][0].vb.mapSceneToView(pos), self.items[key].image
            r = float(np.hypot(p.x(), p.y()))
            i = round((r - im.range_m[0]) / (im.range_m[1] - im.range_m[0]))
            j = round((p.x() / max(r, 1e-9) - im.sin_bearing[0]) / (im.sin_bearing[1] - im.sin_bearing[0]))
            if p.y() > 0 and 0 <= i < im.range_m.size and 0 <= j < im.sin_bearing.size:
                level = 20 * np.log10(max(abs(im.data[i, j]), 1e-12))
                if im.calibrated:
                    level += strength_offset(self.items[key].cfg, self.items[key].ping, np.array([r]))[0] - 10 * np.log10(2)
                text = tr("{name}: range {r:.2f} m, bearing {b:.2f}\u00b0, {v:.1f} dB", name=tr(ALGORITHMS[key].name, "choice"),
                          r=r, b=float(np.degrees(np.arcsin(im.sin_bearing[j]))), v=float(level))
        self.readout.setText(text)

    # ------------------------------------------------------------------ cuts and numbers

    def _metrics(self, key: str):
        return next((m for m in self.items[key].metrics if m.id == self.target.currentText()), None)

    def _cuts(self, key: str) -> tuple[tuple[np.ndarray, np.ndarray], tuple[np.ndarray, np.ndarray]]:
        """Sine of bearing and range with dB below the peak, through the target or the strongest point."""
        im, m = self.items[key].image, self._metrics(key)
        i, j = (m.row, m.column) if m else np.unravel_index(int(np.argmax(np.abs(im.data))), im.data.shape)
        a, b = np.abs(im.data[i]), np.abs(im.data[:, j])
        top = float(b[i])
        if top < 1e-6 * a.max():                               # nothing at the target, as SLSC in noise
            top = float(a.max())
        top = max(top, 1e-12)
        return tuple((x, np.maximum(20 * np.log10(np.maximum(q, 1e-12) / top), FLOOR_DB))
                     for x, q in ((im.sin_bearing, a), (im.range_m, b)))

    def _draw_cuts(self) -> None:
        keys = self.shown()
        self._cross = {}
        lines = {self.bearing_cut: {}, self.range_cut: {}}
        for w in lines:
            w.clear()
        order = sorted(keys, key=lambda k: (k == self.current, k in self.colors))
        for k in order:
            color, width = self.colors.get(k, "#b9c0c9"), 2.4 if k == self.current else 1.4 if k in self.colors else 1
            for w, (x, y) in zip(lines, self._cuts(k)):
                w.plot(x, y, pen=theme.pen(color, width), antialias=True)
                lines[w][k] = (x, y)
        if not keys:
            return
        m, im = self._metrics(keys[0]), self.items[keys[0]].image
        self.bearing_cut.setXRange(im.sin_bearing[0], im.sin_bearing[-1], padding=0.01)
        center = im.range_m[m.row] if m else float(im.range_m.mean())
        self.range_cut.setXRange(max(im.range_m[0], center - 1.5), min(im.range_m[-1], center + 1.5), padding=0)
        for w in lines:
            high = max(5.0, max(float(y.max()) for _, y in lines[w].values()) + 2) if w is self.bearing_cut else 5.0
            w.setYRange(high - 65, high, padding=0)
            line = pg.InfiniteLine(angle=90, pen=theme.pen(theme.MUTED))
            tip = pg.TextItem(anchor=(0, 0), fill=pg.mkBrush(255, 255, 255, 235), border=theme.pen(theme.BORDER))
            for q in (line, tip):
                q.setZValue(50)
                q.hide()
                w.addItem(q, ignoreBounds=True)
            self._cross[w] = (line, tip, lines[w])
        named = [k for k in keys if k in self.colors]
        parts = [(self.colors[k], tr(ALGORITHMS[k].name, "choice"), k == self.current) for k in named]
        if len(named) < len(keys):
            parts.append(("#b9c0c9", tr("others"), False))
        self.legend.setText("&nbsp;&nbsp;&nbsp; ".join(          # each entry stays on one line
            f'<span style="color:{c}">\u2501\u2501</span>&nbsp;' + ("<b>{}</b>" if bold else "{}").format(
                name.replace(" ", "&nbsp;")) for c, name, bold in parts))

    def _cut_hover(self, w: pg.PlotWidget, pos) -> None:
        if w not in self._cross:
            return
        line, tip, series = self._cross[w]
        on = w.plotItem.vb.sceneBoundingRect().contains(pos)
        line.setVisible(on)
        tip.setVisible(on)
        if not on:
            return
        p = w.plotItem.vb.mapSceneToView(pos)
        x = next(iter(series.values()))[0]
        k = int(np.clip(np.searchsorted(x, p.x()), 0, x.size - 1))
        at = float(x[k])
        line.setPos(at)
        head = tr("Bearing {b:.2f}\u00b0", b=float(np.degrees(np.arcsin(at)))) if w is self.bearing_cut else \
            tr("Range {r:.3f} m", r=at)
        rows = sorted(((float(y[k]), key) for key, (_, y) in series.items()), reverse=True)[:12]
        tip.setHtml(f'<span style="color:{theme.MUTED}">{head}</span>' + "".join(
            f'<br><span style="color:{self.colors.get(key, "#b9c0c9")}">\u2501</span> <b style="color:{theme.TEXT}">'
            f'{"&lt; " if v <= FLOOR_DB else ""}{v:.1f} dB</b> <span style="color:{theme.MUTED}">'
            f'{tr(ALGORITHMS[key].name, "choice")}</span>' for v, key in rows))
        (x0, x1), (_, y1) = w.plotItem.vb.viewRange()
        tip.setAnchor((1, 0) if at > (x0 + x1) / 2 else (0, 0))
        tip.setPos(at, y1)

    def _fill_table(self) -> None:
        keys = self.shown()
        self.table.setSortingEnabled(False)
        self.table.setRowCount(len(keys))
        for i, k in enumerate(keys):
            m = self._metrics(k)
            name = QtWidgets.QTableWidgetItem(tr(ALGORITHMS[k].name, "choice"))
            name.setData(Qt.ItemDataRole.UserRole, k)
            self.table.setItem(i, 0, name)
            nan = float("nan")
            values = [(self.items[k].image.elapsed_s, "{:.2f}")] + ([(nan, "")] * 8 if m is None else [
                (m.level_error_db, "{:+.1f}"), (1e3 * m.range_error_m, "{:+.1f}"), (m.bearing_error_deg, "{:+.3f}"),
                (1e3 * m.range_width_m, "{:.1f}"), (m.bearing_width_deg, "{:.3f}"), (m.sidelobe_db, "{:.1f}"),
                (m.contrast_db, "{:.1f}"), (m.shadow_db, "{:.1f}")])
            for j, (v, form) in enumerate(values, start=1):
                text = "\u2013" if v != v else form.format(v).replace("inf", "\u221e").replace("-", "\u2212")
                q = _Number(text, v)
                q.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                self.table.setItem(i, j, q)
        self.table.setSortingEnabled(True)
