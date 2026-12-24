"""Small helpers shared by the plots."""

from __future__ import annotations

import numpy as np
import pyqtgraph as pg
from PySide6 import QtCore, QtGui, QtWidgets

from ...core.api import split_loops
from .. import theme


def closed(points: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """x and y of a closed outline from (N, 2) points given as (y, x) pairs."""
    p = np.concatenate([points, points[:1]])
    return p[:, 1], p[:, 0]


class Polygon(QtWidgets.QGraphicsPathItem):
    """Filled polygon in plot coordinates. A NaN between points starts another loop; loops inside loops are holes."""

    def __init__(self, x, y, *, fill: str, alpha: int, edge: str | None = None):
        path = QtGui.QPainterPath()              # fills by the odd-even rule
        for loop in split_loops(np.column_stack([x, y])):
            path.addPolygon(QtGui.QPolygonF([QtCore.QPointF(float(a), float(b)) for a, b in loop]))
            path.closeSubpath()
        super().__init__(path)
        c = QtGui.QColor(fill)
        c.setAlpha(alpha)
        self.setBrush(c)
        self.setPen(theme.pen(edge) if edge else QtGui.QPen(QtCore.Qt.PenStyle.NoPen))


def text(value: str, x: float, y: float, *, color: str = theme.TEXT, anchor=(0, 0.5)) -> pg.TextItem:
    item = pg.TextItem(value, color=color, anchor=anchor)
    item.setPos(x, y)
    return item


def plot(title: str, left: str, bottom: str, *, equal: bool = False) -> pg.PlotWidget:
    w = pg.PlotWidget()
    w.setTitle(title, color=theme.TEXT, size="10pt")
    w.setLabel("left", left)
    w.setLabel("bottom", bottom)
    for side in ("left", "bottom"):
        w.getAxis(side).enableAutoSIPrefix(False)
    w.showGrid(x=True, y=True, alpha=0.15)
    w.setAspectLocked(equal)
    w.setAccessibleName(title)
    return w


def caption(value: str) -> QtWidgets.QLabel:
    q = QtWidgets.QLabel(value)
    q.setObjectName("muted")
    return q
