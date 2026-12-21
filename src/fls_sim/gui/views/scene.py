"""Scene topology: top-down and side views with coverage, targets and shadow zones."""

from __future__ import annotations

import numpy as np
import pyqtgraph as pg
from PySide6 import QtWidgets
from PySide6.QtCore import Qt, QTimer, Signal, Slot

from ...core.api import ScenePreview, scene_preview
from .. import theme
from ..i18n import tr, tr_message
from ..state import AppState
from ..workers import LatestJob
from .common import Polygon, closed, plot, text

DELAY_MS = 100


class SceneView(QtWidgets.QWidget):
    """Redraws shortly after each edit. Geometry comes from the engine, without simulating echoes."""

    targetClicked = Signal(str)

    def __init__(self, state: AppState, parent=None):
        super().__init__(parent)
        self.state, self.preview, self.selected = state, None, ""
        self._framed = None
        self.top = plot(tr("Top-down view"), tr("North (m)"), tr("East (m)"), equal=True)
        self.side = plot(tr("Side view"), tr("Depth (m)"), tr("Horizontal range from the sonar (m)"))
        self.side.invertY(True)
        self.summary = QtWidgets.QLabel()
        self.summary.setObjectName("muted")
        self.summary.setContentsMargins(10, 6, 10, 6)
        self.summary.setWordWrap(True)
        legend = QtWidgets.QLabel("  ".join(f'<span style="color:{c}">\u25a0</span> {name}' for c, name in (
            ("#a9c9ee", tr("image sector")), ("#dfeaf8", tr("transmit sector")), (theme.TARGET, tr("target")),
            ("#6f7782", tr("seafloor shadow")))))
        legend.setContentsMargins(10, 6, 10, 2)
        split = QtWidgets.QSplitter(Qt.Orientation.Vertical)
        split.addWidget(self.top)
        split.addWidget(self.side)
        split.setStretchFactor(0, 5)
        split.setStretchFactor(1, 2)
        split.setSizes([500, 230])
        col = QtWidgets.QVBoxLayout(self)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(0)
        col.addWidget(legend)
        col.addWidget(split, 1)
        col.addWidget(self.summary)

        self.job = LatestJob(self)
        self.job.done.connect(self.draw)
        self.job.failed.connect(self._failed)
        self.timer = QTimer(self, singleShot=True, interval=DELAY_MS)
        self.timer.timeout.connect(self._submit)
        state.configChanged.connect(self.schedule)
        self.schedule()

    @Slot()
    def schedule(self, *_) -> None:
        self.timer.start()

    def _submit(self) -> None:
        cfg = self.state.cfg
        self.job.submit(lambda: scene_preview(cfg))

    @Slot(str)
    def _failed(self, message: str) -> None:
        self.summary.setText(tr("The scene cannot be drawn: {message}", message=tr_message(message)))

    def set_selected(self, target_id: str) -> None:
        self.selected = target_id
        if self.preview is not None:
            self.draw(self.preview)

    @Slot(object)
    def draw(self, p: ScenePreview) -> None:
        self.preview = p
        self._draw_top(p)
        self._draw_side(p)
        frame = (p.sonar_ned_m, p.look_azimuth_deg, p.record_range_m, p.water_depth_m)
        if frame != self._framed:            # keep the user's zoom while targets are edited
            self._framed = frame
            self.top.autoRange()
            self.side.setXRange(0, p.record_range_m, padding=0.03)
            self.side.setYRange(0, p.water_depth_m, padding=0.22)
        hidden = [t for t in p.targets if t.hidden_by]
        out = [t for t in p.targets if not t.in_view]
        parts = [tr("{count:,} seafloor scatterers", count=p.seafloor_scatterers) if p.seafloor_scatterers else
                 tr("no seafloor reverberation"), tr("{count:,} samples per channel", count=p.samples),
                 tr("{mb:.0f} MB of raw data", mb=p.raw_size_mb)]
        if hidden:
            parts.append(tr("hidden: {names}", names=", ".join(
                tr("{id} behind {other}", id=t.id, other=t.hidden_by) for t in hidden)))
        if out:
            parts.append(tr("outside the image: {names}", names=", ".join(t.id for t in out)))
        self.summary.setText("  |  ".join(parts))

    def _marker(self, w: pg.PlotWidget, t, x: float, y: float) -> None:
        chosen = t.id == self.selected
        dot = pg.ScatterPlotItem([x], [y], size=13 if chosen else 9, brush=pg.mkBrush(theme.TARGET),
                                 pen=theme.pen(theme.TEXT, 2) if chosen else theme.pen(theme.SURFACE))
        dot.sigClicked.connect(lambda *_, k=t.id: self.targetClicked.emit(k))
        dot.setZValue(20)
        w.addItem(dot)
        label = text(t.id, x, y, color=theme.TEXT, anchor=(-0.18, 1.0))
        label.setZValue(21)
        w.addItem(label)

    def _draw_top(self, p: ScenePreview) -> None:
        w = self.top
        w.clear()
        n0, e0, _ = p.sonar_ned_m
        x, y = closed(p.transmit_sector_ne)
        w.addItem(Polygon(x, y, fill=theme.ACCENT, alpha=16))
        x, y = closed(p.image_sector_ne)
        w.addItem(Polygon(x, y, fill=theme.ACCENT, alpha=22, edge=theme.ACCENT))
        a = np.radians(np.linspace(0, 360, 181))
        step = _nice_step(p.record_range_m)
        for r in np.arange(step, p.record_range_m, step):
            if len(p.image_sector_ne) < 3:
                break
            az = np.radians(p.look_azimuth_deg)
            inside = np.cos(a - az) >= 0.0
            seg = np.where(inside, a, np.nan)
            w.plot(e0 + r * np.sin(seg), n0 + r * np.cos(seg), pen=theme.pen(theme.BORDER), connect="finite")
            w.addItem(text(f"{r:g} m", e0 + r * np.sin(az), n0 + r * np.cos(az), color=theme.MUTED, anchor=(0.5, 0.5)))
        for t in p.targets:
            if len(t.shadow_ne) > 2:
                x, y = closed(t.shadow_ne)
                shade = Polygon(x, y, fill=theme.SHADOW, alpha=150)
                shade.setToolTip(tr("Shadow of {id}", id=t.id))
                w.addItem(shade)
        for t in p.targets:
            if len(t.footprint_ne) > 2:
                x, y = closed(t.footprint_ne)
                w.addItem(Polygon(x, y, fill=theme.TARGET, alpha=170, edge=theme.TARGET))
            n, e, _ = t.position_ned_m
            vn, ve, _ = t.velocity_ned_mps
            if vn or ve:                    # one second of travel per 0.2 s of arrow
                w.plot([e, e + 5 * ve], [n, n + 5 * vn], pen=theme.pen(theme.TARGET, 2))
            self._marker(w, t, e, n)
        head = pg.ArrowItem(angle=90 + p.look_azimuth_deg, headLen=16, brush=theme.SONAR, pen=theme.pen(theme.SURFACE))
        head.setPos(e0, n0)
        w.addItem(head)

    def _draw_side(self, p: ScenePreview) -> None:
        w = self.side
        w.clear()
        far, z0, floor = p.record_range_m, p.sonar_ned_m[2], p.water_depth_m
        w.plot([0, far], [0, 0], pen=theme.pen(theme.ACCENT))
        w.plot([0, far], [floor, floor], pen=theme.pen("#8a6d3b", 3))
        w.addItem(text(tr("Surface"), far, 0, color=theme.MUTED, anchor=(1, 1)))
        w.addItem(text(tr("Seafloor"), far, floor, color=theme.MUTED, anchor=(1, 0)))
        # Targets at different bearings overlap in this view, so the selected one stands out.
        focus = any(t.id == self.selected and t.shadow_range_m for t in p.targets)
        for t in sorted(p.targets, key=lambda q: q.id == self.selected):
            if t.shadow_range_m:
                a, b = t.shadow_range_m
                strong = not focus or t.id == self.selected
                w.plot([a, b], [floor, floor], pen=theme.pen(theme.SHADOW if strong else "#b9c0c9", 7))
                if strong:
                    w.plot([0, b], [z0, floor], pen=theme.pen(theme.MUTED, 1, dash=True))
        for t in p.targets:
            if len(t.profile_rd) > 2:
                q = np.concatenate([t.profile_rd, t.profile_rd[:1]])
                w.addItem(Polygon(q[:, 0], q[:, 1], fill=theme.TARGET, alpha=170, edge=theme.TARGET))
            self._marker(w, t, t.ground_range_m, t.position_ned_m[2])
        w.addItem(pg.ScatterPlotItem([0], [z0], size=12, symbol="s", brush=pg.mkBrush(theme.SONAR),
                                     pen=theme.pen(theme.SURFACE)))
        w.addItem(text(tr("Sonar"), 0, z0, anchor=(-0.2, 1.0)))


def _nice_step(span: float) -> float:
    raw = span / 4
    base = 10 ** np.floor(np.log10(raw))
    return float(base * min((1, 2, 2.5, 5, 10), key=lambda q: abs(q * base - raw)))
