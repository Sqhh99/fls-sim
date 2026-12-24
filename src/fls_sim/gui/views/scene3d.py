"""3D view of the scene: seafloor with the sonar image on it, targets, shadows and the imaged beam.

Drawn in software with QPainter, so it needs no graphics driver and also works in remote sessions. The camera always
stays above the seafloor. That makes the drawing order simple: seafloor first, then everything above it from far to near.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from PySide6 import QtCore, QtGui, QtWidgets
from PySide6.QtCore import QPointF, QRectF, Qt, Signal, Slot

from ...core.api import ALGORITHMS, PingResult, ScenePreview, SimConfig, SonarImage, seafloor_drape, split_loops
from .. import theme
from ..display import Display, merged_ranges, prepare_display, strength_offset
from ..i18n import tr
from ..state import AppState
from ..workers import LatestJob
from .common import caption
from .scene import nice_step

OVERVIEW, TOP, SIDE, SONAR_VIEW = "Overview", "From above", "From the side", "From the sonar"
VIEWS = (OVERVIEW, TOP, SIDE, SONAR_VIEW)
FIELD_OF_VIEW = 40.0
FLOOR, HAZE, WATER = (214, 205, 186), (226, 233, 240), (240, 245, 250)


@dataclass
class Camera:
    """Orbits a point. Coordinates are north, east, down."""

    center: np.ndarray
    distance: float
    azimuth: float = 0.0             # direction of view, degrees clockwise from north
    elevation: float = 30.0          # degrees above the horizon

    def basis(self) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """Unit vectors to the right, up and forward."""
        a, e = np.radians(self.azimuth), np.radians(self.elevation)
        return (np.array([-np.sin(a), np.cos(a), 0.0]), np.array([np.sin(e) * np.cos(a), np.sin(e) * np.sin(a), -np.cos(e)]),
                np.array([np.cos(e) * np.cos(a), np.cos(e) * np.sin(a), np.sin(e)]))

    @property
    def eye(self) -> np.ndarray:
        return self.center - self.distance * self.basis()[2]


class Projector:
    """Perspective projection onto a widget of the given size."""

    def __init__(self, camera: Camera, width: float, height: float):
        self.eye, self.axes = camera.eye, np.array(camera.basis())
        self.w, self.h = width, height
        self.f = height / (2 * np.tan(np.radians(FIELD_OF_VIEW / 2)))
        self.near = max(0.01 * camera.distance, 0.02)

    def view(self, p: np.ndarray) -> np.ndarray:
        """Right, up and depth of world points."""
        return (np.atleast_2d(p) - self.eye) @ self.axes.T

    def screen(self, v: np.ndarray) -> np.ndarray:
        """Pixels of points in view coordinates."""
        z = np.maximum(v[:, 2], 1e-9)
        return np.column_stack([self.w / 2 + self.f * v[:, 0] / z, self.h / 2 - self.f * v[:, 1] / z])

    def polygon(self, p: np.ndarray, closed: bool = True) -> QtGui.QPolygonF | None:
        """Polygon or line cut at the near plane. None if nothing is left."""
        v = clip_near(self.view(p), self.near, closed)
        if len(v) < 2:
            return None
        s = np.clip(self.screen(v), -1e5, 1e5)
        return QtGui.QPolygonF([QPointF(x, y) for x, y in s])

    def floor_points(self, depth: float, step: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """North, east and distance where the pixels of a grid look at the plane z = depth. NaN above the horizon."""
        x = (np.arange(step / 2, self.w, step) - self.w / 2) / self.f
        y = (self.h / 2 - np.arange(step / 2, self.h, step)) / self.f
        right, up, ahead = self.axes
        dz = ahead[2] + y * up[2]                               # the right vector is horizontal
        with np.errstate(divide="ignore"):
            t = np.where(dz > 1e-6, (depth - self.eye[2]) / dz, np.nan)[:, None]
        d = [ahead[k] + x[None] * right[k] + y[:, None] * up[k] for k in (0, 1)]
        return self.eye[0] + t * d[0], self.eye[1] + t * d[1], np.broadcast_to(t, d[0].shape)


def clip_near(v: np.ndarray, near: float, closed: bool = True) -> np.ndarray:
    """Part of a polygon or line, given in view coordinates, that lies beyond the near plane."""
    inside = v[:, 2] >= near
    if inside.all():
        return v
    out = []
    n = len(v)
    for i in range(n if closed else n - 1):
        a, b, ia, ib = v[i], v[(i + 1) % n], inside[i], inside[(i + 1) % n]
        if ia:
            out.append(a)
        if ia != ib:
            out.append(a + (b - a) * (near - a[2]) / (b[2] - a[2]))
    if not closed and inside[-1]:
        out.append(v[-1])
    return np.array(out).reshape(-1, 3)


@dataclass(frozen=True)
class Drape:
    """Sonar image on the seafloor in dB."""

    grid: np.ndarray          # (north, east)
    north: np.ndarray
    east: np.ndarray
    top: float


def make_drape(cfg: SimConfig, ping: PingResult, image: SonarImage, display: Display | None) -> Drape:
    display = display or prepare_display(image)
    k = max(q for q in display.levels if q == 1 or display.levels[q].shape[0] >= 700 or q == min(display.levels))
    r = merged_ranges(image, display, k)
    v = display.levels[k]
    if image.calibrated:
        v = v + strength_offset(cfg, ping, r)[:, None]
    grid, north, east = seafloor_drape(cfg, r, image.sin_bearing, v)
    return Drape(grid, north, east, float(np.nanmax(grid)) if np.isfinite(grid).any() else 0.0)


class Canvas(QtWidgets.QWidget):
    """Draws the scene and turns mouse and keyboard input into camera moves."""

    targetClicked = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.preview: ScenePreview | None = None
        self.drape: Drape | None = None
        self.camera = Camera(np.zeros(3), 60.0)
        self.selected = ""
        self.stretch, self.span = 1.0, 50
        self.colors = np.zeros((256, 3), np.uint8)
        self.show = {"beam": True, "shadows": True, "labels": True}
        self._last: QPointF | None = None
        self._moved = 0.0
        self._marks: list[tuple[str, QPointF]] = []
        self.setMinimumSize(320, 240)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAccessibleName(tr("3D scene"))
        self.setCursor(Qt.CursorShape.OpenHandCursor)

    # ------------------------------------------------------------------ geometry

    def _z(self, p: np.ndarray) -> np.ndarray:
        """Heights above the seafloor stretched for display."""
        q = np.array(np.atleast_2d(p), float)
        floor = self.preview.water_depth_m
        q[:, 2] = floor + (q[:, 2] - floor) * self.stretch
        return q

    def look(self, view: str) -> None:
        """Move the camera to a preset."""
        p = self.preview
        if p is None:
            return
        reach = max((np.linalg.norm(np.array(t.position_ned_m[:2]) - p.sonar_ned_m[:2]) for t in p.targets if t.in_view),
                    default=0.6 * p.record_range_m)
        reach = float(np.clip(1.25 * reach, 0.2 * p.record_range_m, p.record_range_m))
        az = np.radians(p.look_azimuth_deg)
        sonar = self._z(np.array(p.sonar_ned_m))[0]
        middle = np.array([sonar[0] + 0.5 * reach * np.cos(az), sonar[1] + 0.5 * reach * np.sin(az), p.water_depth_m])
        a = p.look_azimuth_deg
        self.camera = {OVERVIEW: Camera(middle, 1.75 * reach, a + 35, 28), TOP: Camera(middle, 2.0 * reach, a, 90),
                       SIDE: Camera((middle + sonar) / 2 * [1, 1, 0] + [0, 0, (p.water_depth_m + sonar[2]) / 2], 1.6 * reach, a - 90, 3),
                       SONAR_VIEW: Camera(middle, float(np.linalg.norm(middle - sonar)) + 0.12 * reach, a,
                                          float(np.degrees(np.arctan2(middle[2] - sonar[2], 0.5 * reach))))}[view]
        self._limit()
        self.update()

    def _limit(self) -> None:
        """Keep the camera above the seafloor and within reach of the scene."""
        c, far = self.camera, self.preview.record_range_m if self.preview else 100.0
        c.distance = float(np.clip(c.distance, 0.02 * far, 8 * far))
        c.elevation = float(np.clip(c.elevation, 2.0, 90.0))
        if self.preview:
            c.center[2] = min(c.center[2], self.preview.water_depth_m)

    def orbit(self, azimuth: float, elevation: float) -> None:
        self.camera.azimuth = (self.camera.azimuth + azimuth) % 360
        self.camera.elevation += elevation
        self._limit()
        self.update()

    def pan(self, dx: float, dy: float) -> None:
        """Move the seafloor under the camera by pixels."""
        c = self.camera
        scale = 2 * c.distance * np.tan(np.radians(FIELD_OF_VIEW / 2)) / max(self.height(), 1)
        a = np.radians(c.azimuth)
        lift = max(np.sin(np.radians(c.elevation)), 0.2)
        c.center = c.center - dx * scale * np.array([-np.sin(a), np.cos(a), 0]) + dy * scale / lift * np.array(
            [np.cos(a), np.sin(a), 0])
        self.update()

    def zoom(self, factor: float) -> None:
        self.camera.distance *= factor
        self._limit()
        self.update()

    # ------------------------------------------------------------------ input

    def mousePressEvent(self, e) -> None:
        self._last, self._moved = e.position(), 0.0
        self.setCursor(Qt.CursorShape.ClosedHandCursor)

    def mouseMoveEvent(self, e) -> None:
        if self._last is None:
            return
        d = e.position() - self._last
        self._last = e.position()
        self._moved += abs(d.x()) + abs(d.y())
        if e.buttons() & Qt.MouseButton.LeftButton and not e.modifiers() & Qt.KeyboardModifier.ShiftModifier:
            self.orbit(-0.35 * d.x(), 0.35 * d.y())
        else:
            self.pan(d.x(), d.y())

    def mouseReleaseEvent(self, e) -> None:
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self._last = None
        if self._moved < 4 and self._marks:
            name, at = min(self._marks, key=lambda q: (q[1] - e.position()).manhattanLength())
            if (at - e.position()).manhattanLength() < 24:
                self.targetClicked.emit(name)

    def mouseDoubleClickEvent(self, _) -> None:
        self.look(OVERVIEW)

    def wheelEvent(self, e) -> None:
        self.zoom(0.999 ** (e.angleDelta().y() or e.angleDelta().x()))
        e.accept()

    def keyPressEvent(self, e) -> None:
        key = Qt.Key
        if e.key() in (key.Key_Left, key.Key_Right):
            self.orbit(5 if e.key() == key.Key_Left else -5, 0)
        elif e.key() in (key.Key_Up, key.Key_Down):
            self.orbit(0, 5 if e.key() == key.Key_Up else -5)
        elif e.key() in (key.Key_Plus, key.Key_Equal, key.Key_Minus):
            self.zoom(1.15 if e.key() == key.Key_Minus else 1 / 1.15)
        else:
            super().keyPressEvent(e)

    # ------------------------------------------------------------------ drawing

    def paintEvent(self, _) -> None:
        q = QtGui.QPainter(self)
        self.render_scene(q, self.width(), self.height())
        q.end()

    def render_scene(self, q: QtGui.QPainter, width: int, height: int) -> None:
        q.fillRect(QRectF(0, 0, width, height), QtGui.QColor(*WATER))
        self._marks = []
        if self.preview is None:
            return
        q.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        view = Projector(self.camera, width, height)
        self._draw_floor(q, view, width, height)
        self._draw_on_floor(q, view)
        self._draw_solids(q, view)
        self._draw_labels(q, view)

    def _draw_floor(self, q: QtGui.QPainter, view: Projector, width: int, height: int) -> None:
        p, step = self.preview, 2
        north, east, far = view.floor_points(p.water_depth_m, step)
        haze = np.clip(np.nan_to_num(far, nan=1e9) / (5 * p.record_range_m + 2 * self.camera.distance), 0, 1)[..., None] ** 0.8
        color = np.asarray(FLOOR) * (1 - haze) + np.asarray(HAZE) * haze
        d = self.drape
        if d is not None:
            i = (north - d.north[0]) / (d.north[1] - d.north[0])
            j = (east - d.east[0]) / (d.east[1] - d.east[0])
            ok = (i >= 0) & (i < d.north.size - 0.5) & (j >= 0) & (j < d.east.size - 0.5)      # False for NaN
            level = np.full(i.shape, np.nan)
            level[ok] = d.grid[np.minimum((i[ok] + 0.5).astype(int), d.north.size - 1),
                               np.minimum((j[ok] + 0.5).astype(int), d.east.size - 1)]
            ok = np.isfinite(level)
            shade = np.clip((level[ok] - d.top + self.span) / self.span, 0, 1)
            color[ok] = self.colors[(255 * shade).astype(int)]
        rgba = np.empty((*far.shape, 4), np.uint8)
        rgba[..., :3], rgba[..., 3] = color, np.where(np.isfinite(far), 255, 0)
        image = QtGui.QImage(rgba.data, far.shape[1], far.shape[0], 4 * far.shape[1], QtGui.QImage.Format.Format_RGBA8888)
        q.setRenderHint(QtGui.QPainter.RenderHint.SmoothPixmapTransform)
        q.drawImage(QRectF(0, 0, far.shape[1] * step, far.shape[0] * step), image)

    def _fill(self, q, view, points, fill: str | QtGui.QColor, alpha: int = 255, edge: QtGui.QPen | None = None) -> None:
        self._fill_loops(q, view, [points], fill, alpha, edge)

    def _fill_loops(self, q, view, loops, fill: str | QtGui.QColor, alpha: int = 255, edge: QtGui.QPen | None = None) -> None:
        """Fill between loops, so that a loop inside another one stays open."""
        path = QtGui.QPainterPath()
        for points in loops:
            s = view.polygon(points)
            if s is not None:
                path.addPolygon(s)
                path.closeSubpath()
        if path.isEmpty():
            return
        c = QtGui.QColor(fill)
        c.setAlpha(alpha)
        q.setBrush(c)
        q.setPen(edge or QtGui.QPen(Qt.PenStyle.NoPen))
        q.drawPath(path)

    def _line(self, q, view, points, pen: QtGui.QPen) -> None:
        s = view.polygon(np.atleast_2d(points), closed=False)
        if s is not None:
            q.setPen(pen)
            q.setBrush(Qt.BrushStyle.NoBrush)
            q.drawPolyline(s)

    def _on_floor(self, ne: np.ndarray) -> np.ndarray:
        return np.column_stack([ne, np.full(len(ne), self.preview.water_depth_m)])

    def _draw_on_floor(self, q: QtGui.QPainter, view: Projector) -> None:
        p = self.preview
        n0, e0, _ = p.sonar_ned_m
        dark = self.drape is not None
        pen = theme.pen("#ffffff" if dark else "#a99f88", 1)
        c = pen.color()
        c.setAlpha(110 if dark else 200)
        pen.setColor(c)
        az = np.radians(p.look_azimuth_deg + np.linspace(-90, 90, 91))
        for r in np.arange(nice_step(p.record_range_m), p.record_range_m * 1.001, nice_step(p.record_range_m)):
            ring = self._on_floor(np.column_stack([n0 + r * np.cos(az), e0 + r * np.sin(az)]))
            self._line(q, view, ring, pen)
        self._line(q, view, self._on_floor(np.vstack([p.image_sector_ne, p.image_sector_ne[:1]])), theme.pen(theme.ACCENT, 1.4))
        if self.show["shadows"]:
            for t in p.targets:
                if len(t.shadow_ne) > 2:
                    outline = theme.pen("#ffffff", 1.4, dash=True) if dark else None
                    self._fill_loops(q, view, [self._on_floor(p) for p in split_loops(t.shadow_ne)], theme.SHADOW,
                                     60 if dark else 165, outline)

    def _draw_solids(self, q: QtGui.QPainter, view: Projector) -> None:
        """Everything above the seafloor, from far to near."""
        p = self.preview
        jobs = []
        sonar = self._z(np.array(p.sonar_ned_m))[0]
        if self.show["beam"]:
            upper, lower = self._z(p.beam_ned[0]), self._z(p.beam_ned[1])
            edge = theme.pen(theme.ACCENT, 1)

            def beam() -> None:
                for side in (upper, lower):
                    self._fill(q, view, np.vstack([sonar, side]), theme.ACCENT, 20)
                    self._line(q, view, np.vstack([sonar, side, sonar]), edge)
                for k in (0, -1):
                    self._line(q, view, np.array([upper[k], lower[k]]), edge)

            jobs.append((np.inf, beam))                         # translucent, so behind everything solid
        for t in p.targets:
            at = self._z(np.array(t.position_ned_m))[0]
            chosen = t.id == self.selected
            foot = np.array([at[0], at[1], p.water_depth_m])
            jobs.append((view.view(foot)[0, 2] + 1e-3, lambda a=at, b=foot: self._line(
                q, view, np.array([a, b]), theme.pen(theme.MUTED, 1, dash=True))))
            if chosen:
                jobs.append((view.view((at + sonar) / 2)[0, 2], lambda a=at: self._line(
                    q, view, np.array([sonar, a]), theme.pen(theme.TARGET, 1.4, dash=True))))
            if len(t.faces):
                v = self._z(t.vertices)
                middle = v.mean(0)

                jobs.append((view.view(middle)[0, 2], lambda v=v, f=t.faces, s=chosen: self._draw_solid(q, view, v, f, s)))
            else:
                jobs.append((view.view(at)[0, 2], lambda a=at, s=chosen: self._ball(q, view, a, 7 if s else 5, theme.TARGET, s)))
            speed = np.array(t.velocity_ned_mps)
            if speed.any():
                tip = self._z(np.array(t.position_ned_m) + 5 * speed)[0]
                jobs.append((view.view((at + tip) / 2)[0, 2], lambda a=at, b=tip: self._line(
                    q, view, np.array([a, b]), theme.pen(theme.TARGET, 2.4))))

        def body() -> None:
            self._line(q, view, np.array([sonar, [sonar[0], sonar[1], p.water_depth_m]]), theme.pen(theme.MUTED, 1, dash=True))
            ends = self._z(p.array_ends_ned)
            middle, half = ends.mean(0), (ends[1] - ends[0]) / 2
            size = max(np.linalg.norm(half), 0.012 * self.camera.distance)      # the array itself is only decimeters long
            if np.linalg.norm(half) > 0:
                half = half / np.linalg.norm(half) * size
                self._line(q, view, np.array([middle - half, middle + half]), theme.pen(theme.SONAR, 5))
            self._ball(q, view, sonar, 5, theme.SONAR, False)

        jobs.append((view.view(sonar)[0, 2], body))
        for _, draw in sorted(jobs, key=lambda j: -j[0]):
            draw()

    def _draw_solid(self, q: QtGui.QPainter, view: Projector, v: np.ndarray, faces, chosen: bool) -> None:
        """Shaded faces that are turned to the camera, from far to near."""
        first = np.array([f[:3] for f in faces]) if isinstance(faces, list) else faces
        normal = np.cross(v[first[:, 1]] - v[first[:, 0]], v[first[:, 2]] - v[first[:, 1]])
        normal /= np.maximum(np.linalg.norm(normal, axis=1, keepdims=True), 1e-12)
        middle = np.array([v[list(f)].mean(0) for f in faces]) if isinstance(faces, list) else v[faces].mean(1)
        seen = np.flatnonzero(np.einsum("ki,ki->k", normal, view.eye - middle) > 0)
        seen = seen[np.argsort(-view.view(middle[seen])[:, 2], kind="stable")]
        light = np.array([-0.35, -0.45, -0.82])                 # from above, slightly from one side
        shades = (32 * np.maximum(normal @ light, 0)).astype(int)
        base = QtGui.QColor(theme.TARGET)
        colors = {k: QtGui.QColor(*(int(min(255, c * (0.55 + 0.45 * k / 32) * 1.15)) for c in base.getRgb()[:3]))
                  for k in set(shades[seen])}
        inside = view.view(v)
        if inside[:, 2].min() < view.near:                      # partly behind the camera: cut face by face
            for i in seen:
                self._fill(q, view, v[list(faces[i])], colors[shades[i]], 255, QtGui.QPen(colors[shades[i]], 0.8))
            return
        points = [QPointF(x, y) for x, y in np.clip(view.screen(inside), -1e5, 1e5)]
        if chosen:
            # An outline: the faces once with a wide pen, then the faces themselves on top.
            q.setPen(QtGui.QPen(QtGui.QColor(theme.TEXT), 4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            for i in seen:
                q.drawPolygon(QtGui.QPolygonF([points[k] for k in faces[i]]))
        for i in seen:
            c = colors[shades[i]]
            q.setBrush(c)
            q.setPen(QtGui.QPen(c, 0.8))                        # closes the seams between faces
            q.drawPolygon(QtGui.QPolygonF([points[k] for k in faces[i]]))

    def _ball(self, q, view: Projector, at: np.ndarray, radius: float, color: str, ring: bool) -> None:
        v = view.view(at)
        if v[0, 2] < view.near:
            return
        x, y = view.screen(v)[0]
        q.setBrush(QtGui.QColor(color))
        q.setPen(theme.pen(theme.TEXT, 2) if ring else theme.pen(theme.SURFACE, 1.5))
        q.drawEllipse(QPointF(x, y), radius, radius)

    def _draw_labels(self, q: QtGui.QPainter, view: Projector) -> None:
        p = self.preview
        font = q.font()
        metrics = QtGui.QFontMetricsF(font)

        def write(text: str, at: np.ndarray, *, strong: bool = False, offset=(9, -9)) -> QPointF | None:
            v = view.view(at)
            if v[0, 2] < view.near:
                return None
            x, y = view.screen(v)[0]
            if not (-50 < x < view.w + 50 and -50 < y < view.h + 50):
                return None
            box = metrics.boundingRect(text).translated(x + offset[0], y + offset[1]).adjusted(-4, -2, 4, 2)
            q.setPen(Qt.PenStyle.NoPen)
            q.setBrush(QtGui.QColor(255, 255, 255, 235 if strong else 185))
            q.drawRoundedRect(box, 3, 3)
            q.setPen(QtGui.QColor(theme.TEXT if strong else theme.MUTED))
            q.drawText(QPointF(x + offset[0], y + offset[1]), text)
            return QPointF(x, y)

        if self.show["labels"]:
            step, az = nice_step(p.record_range_m), np.radians(p.look_azimuth_deg)
            for r in np.arange(step, p.record_range_m * 1.001, step):
                write(f"{r:g} m", np.array([p.sonar_ned_m[0] + r * np.cos(az), p.sonar_ned_m[1] + r * np.sin(az),
                                            p.water_depth_m]), offset=(-10, 4))
            write(tr("Sonar"), self._z(np.array(p.sonar_ned_m))[0])
        for t in p.targets:
            at = self._z(np.array(t.position_ned_m))
            v = view.view(at)
            if v[0, 2] >= view.near:
                self._marks.append((t.id, QPointF(*view.screen(v)[0])))
            if self.show["labels"]:
                write(t.id, at, strong=t.id == self.selected)
        self._compass(q, view)

    def _compass(self, q: QtGui.QPainter, view: Projector) -> None:
        a = np.radians(self.camera.azimuth)
        center, r = QPointF(view.w - 42, 44), 17.0
        tip = QPointF(center.x() - r * np.sin(a), center.y() - r * np.cos(a) * max(np.sin(np.radians(self.camera.elevation)), 0.25))
        q.setPen(theme.pen(theme.BORDER, 1))
        q.setBrush(QtGui.QColor(255, 255, 255, 200))
        q.drawEllipse(center, r + 20, r + 20)
        q.setPen(theme.pen(theme.BAD, 2.4))
        q.drawLine(center, tip)
        q.setPen(QtGui.QColor(theme.TEXT))
        away = 11 / max(np.hypot(tip.x() - center.x(), tip.y() - center.y()), 1.0)       # the letter stands beyond the needle
        tip += (tip - center) * away
        q.drawText(QRectF(tip.x() - 9, tip.y() - 9, 18, 18), Qt.AlignmentFlag.AlignCenter, tr("N", "compass"))


class Scene3DView(QtWidgets.QWidget):
    """Canvas with its controls. Geometry comes from the same preview as the 2D scene."""

    def __init__(self, state: AppState, parent=None):
        super().__init__(parent)
        self.state = state
        self.images: dict[str, tuple[SimConfig, PingResult, SonarImage, Display | None]] = {}
        self.maps = theme.colormaps()
        self.canvas = Canvas()
        self.targetClicked = self.canvas.targetClicked
        self._framed = None

        def combo(name: str) -> QtWidgets.QComboBox:
            q = QtWidgets.QComboBox()
            q.setAccessibleName(name)
            top.addWidget(caption(name))
            top.addWidget(q)
            top.addSpacing(10)
            return q

        def slider(name: str, low: int, high: int, value: int) -> tuple[QtWidgets.QSlider, QtWidgets.QLabel]:
            q, read = QtWidgets.QSlider(Qt.Orientation.Horizontal), QtWidgets.QLabel()
            q.setRange(low, high)
            q.setValue(value)
            q.setMaximumWidth(130)
            q.setAccessibleName(name)
            for w in (caption(name), q, read):
                low_row.addWidget(w)
            low_row.addSpacing(10)
            return q, read

        top, low_row = QtWidgets.QHBoxLayout(), QtWidgets.QHBoxLayout()
        top.setContentsMargins(10, 8, 10, 4)
        low_row.setContentsMargins(10, 0, 10, 8)
        top.setSpacing(6)
        low_row.setSpacing(6)
        for name in VIEWS:
            b = QtWidgets.QPushButton(tr(name))
            b.clicked.connect(lambda *_, n=name: self.canvas.look(n))
            top.addWidget(b)
        top.addSpacing(10)
        self.source = combo(tr("Seafloor shows"))
        self.source.setMinimumWidth(150)
        self.cmap = combo(tr("Color map"))
        for name in self.maps:
            self.cmap.addItem(tr(name), name)
        top.addStretch(1)
        self.stretch, self.stretch_text = slider(tr("Vertical scale"), 10, 50, 10)
        self.span, self.span_text = slider(tr("Dynamic range"), 10, 100, 50)
        self.boxes = {}
        for key, name in (("beam", tr("Beam")), ("shadows", tr("Predicted shadows")), ("labels", tr("Labels"))):
            box = QtWidgets.QCheckBox(name)
            box.setChecked(True)
            box.toggled.connect(self._restyle)
            low_row.addWidget(box)
            self.boxes[key] = box
        low_row.addStretch(1)
        self.help = caption(tr("Drag to turn, Shift+drag to move, scroll to zoom, double-click to reset. Click a target to select it."))
        self.help.setContentsMargins(12, 4, 12, 6)
        self.help.setWordWrap(True)
        col = QtWidgets.QVBoxLayout(self)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(0)
        col.addLayout(top)
        col.addLayout(low_row)
        col.addWidget(self.canvas, 1)
        col.addWidget(self.help)

        self.job = LatestJob(self)
        self.job.done.connect(self._on_drape)
        self.source.currentIndexChanged.connect(self._choose)
        for w in (self.stretch, self.span):
            w.valueChanged.connect(self._restyle)
        self.cmap.currentIndexChanged.connect(self._restyle)
        state.resultsChanged.connect(self._results)
        self._list_images(None)
        self._restyle()

    @Slot(object)
    def set_preview(self, p: ScenePreview) -> None:
        self.canvas.preview = p
        frame = (p.sonar_ned_m, p.look_azimuth_deg, p.record_range_m, p.water_depth_m)
        if frame != self._framed:             # keep the camera while targets are edited
            self._framed = frame
            self.canvas.look(OVERVIEW)
        self.canvas.update()

    def set_selected(self, target_id: str) -> None:
        self.canvas.selected = target_id
        self.canvas.update()

    # ------------------------------------------------------------------ sonar image on the seafloor

    @Slot(object)
    def _results(self, results) -> None:
        if results is None or any(ping is not results.ping for _, ping, _, _ in self.images.values()):
            self.images = {}
            self._list_images(None)
        if results is not None and results.image is not None:
            self.add_image(results.cfg, results.ping, results.image, None, show=True)

    def add_image(self, cfg: SimConfig, ping: PingResult, image: SonarImage, display: Display | None, *, show=False) -> None:
        """Offer an image for the seafloor. The first one is shown at once."""
        if any(q[1] is not ping for q in self.images.values()):
            self.images = {}
        first = not self.images
        again = self.source.currentData() == image.method
        self.images[image.method] = (cfg, ping, image, display)
        self._list_images(image.method if show or first else self.source.currentData())
        if again:
            self._choose()

    def _list_images(self, chosen: str | None) -> None:
        before = self.source.currentData()
        blocked = self.source.blockSignals(True)
        self.source.clear()
        self.source.addItem(tr("no image"), None)
        for k in ALGORITHMS:
            if k in self.images:
                self.source.addItem(tr(ALGORITHMS[k].name, "choice"), k)
        self.source.setCurrentIndex(max(0, self.source.findData(chosen)))
        self.source.blockSignals(blocked)
        if self.source.currentData() != before or chosen is None:
            self._choose()

    @Slot()
    def _choose(self, *_) -> None:
        key = self.source.currentData()
        if key not in self.images:
            self.job.latest += 1              # drop a drape that is still being computed
            self.canvas.drape = None
            self.canvas.update()
            return
        cfg, ping, image, display = self.images[key]
        self.job.submit(lambda: (key, make_drape(cfg, ping, image, display)))

    @Slot(object)
    def _on_drape(self, data: tuple[str, Drape]) -> None:
        if data[0] == self.source.currentData():
            self.canvas.drape = data[1]
            self.canvas.update()

    @Slot()
    def _restyle(self, *_) -> None:
        c = self.canvas
        c.stretch, c.span = self.stretch.value() / 10, self.span.value()
        c.colors = self.maps[self.cmap.currentData()].getLookupTable(0, 1, 256)[:, :3].astype(np.uint8)
        c.show = {k: b.isChecked() for k, b in self.boxes.items()}
        self.stretch_text.setText(f"{c.stretch:.1f}\u00d7")
        self.span_text.setText(f"{c.span} dB")
        c.update()
