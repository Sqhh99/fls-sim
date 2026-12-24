"""One editor widget per kind of configuration field. All share ``value``, ``set_value`` and ``edited``."""

from __future__ import annotations

from pathlib import Path

from PySide6 import QtGui, QtWidgets
from PySide6.QtCore import QLocale, QSignalBlocker, Qt, Signal

from ..i18n import tr
from . import labels

_WIDE = 1e12


def mark(widget: QtWidgets.QWidget, problem: str | None) -> None:
    """Show or clear the red outline of an editor."""
    if bool(widget.property("invalid")) != bool(problem):
        widget.setProperty("invalid", bool(problem))
        widget.style().unpolish(widget)
        widget.style().polish(widget)


class NumberEdit(QtWidgets.QDoubleSpinBox):
    """Number field that keeps every digit, accepts 100e3 and ignores the wheel until clicked."""

    edited = Signal()

    def __init__(self, low: float | None = None, high: float | None = None, suffix: str = "", *, integer: bool = False,
                 parent=None):
        super().__init__(parent)
        self._integer = integer
        self.setLocale(QLocale.c())
        self.setDecimals(0 if integer else 9)
        self.setRange(-_WIDE if low is None else low, _WIDE if high is None else high)
        self.setStepType(QtWidgets.QAbstractSpinBox.StepType.AdaptiveDecimalStepType)
        self.setKeyboardTracking(False)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMinimumWidth(56)
        self.setButtonSymbols(QtWidgets.QAbstractSpinBox.ButtonSymbols.NoButtons)
        if suffix:
            self.setSuffix(suffix if suffix == "°" else " " + suffix)
        self.valueChanged.connect(lambda _: self.edited.emit())

    def textFromValue(self, v: float) -> str:
        return str(int(round(v))) if self._integer else f"{v:.10g}"

    def _plain(self, text: str) -> str:
        return text.removesuffix(self.suffix()).strip()

    def valueFromText(self, text: str) -> float:
        try:
            return float(self._plain(text))
        except ValueError:
            return self.value()

    def validate(self, text: str, pos: int):
        t = self._plain(text)
        try:
            ok = self.minimum() <= float(t) <= self.maximum()
            state = QtGui.QValidator.State.Acceptable if ok else QtGui.QValidator.State.Intermediate
        except ValueError:
            state = QtGui.QValidator.State.Intermediate if all(c in "0123456789.+-eE" for c in t) else \
                QtGui.QValidator.State.Invalid
        return state, text, pos

    def wheelEvent(self, e: QtGui.QWheelEvent) -> None:
        if self.hasFocus():
            super().wheelEvent(e)
        else:
            e.ignore()

    def get(self) -> float | int:
        return int(round(self.value())) if self._integer else self.value()

    def set_value(self, v) -> None:
        with QSignalBlocker(self):
            self.setValue(float(v))


class BoolEdit(QtWidgets.QCheckBox):
    edited = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.toggled.connect(lambda _: self.edited.emit())

    def get(self) -> bool:
        return self.isChecked()

    def set_value(self, v) -> None:
        with QSignalBlocker(self):
            self.setChecked(bool(v))


class ChoiceEdit(QtWidgets.QComboBox):
    edited = Signal()

    def __init__(self, options, parent=None):
        super().__init__(parent)
        for o in options:
            self.addItem(labels.choice(o), o)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMinimumContentsLength(6)
        self.setSizeAdjustPolicy(QtWidgets.QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.currentIndexChanged.connect(lambda _: self.edited.emit())

    def wheelEvent(self, e: QtGui.QWheelEvent) -> None:
        e.ignore()

    def get(self):
        return self.currentData()

    def set_value(self, v) -> None:
        with QSignalBlocker(self):
            self.setCurrentIndex(max(0, self.findData(v)))


class TextEdit(QtWidgets.QLineEdit):
    edited = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.editingFinished.connect(self._commit)
        self._last = ""

    def _commit(self) -> None:
        if self.text() != self._last:
            self._last = self.text()
            self.edited.emit()

    def get(self):
        return self.text().strip()

    def set_value(self, v) -> None:
        self._last = "" if v is None else str(v)
        with QSignalBlocker(self):
            self.setText(self._last)


class IntegerText(TextEdit):
    """Whole number of any size, for the random seed."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMaxLength(19)

    def get(self):
        t = self.text().strip()
        return int(t) if t.lstrip("-").isdigit() else t


class IntListEdit(TextEdit):
    """Channel numbers separated by commas; ranges such as 3-6 are allowed."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setPlaceholderText(tr("for example 3, 17, 40-43"))

    def get(self):
        out: list = []
        for part in self.text().replace(";", ",").split(","):
            part = part.strip()
            if not part:
                continue
            a, sep, b = part.partition("-")
            if a.strip().isdigit() and (not sep or b.strip().isdigit()):
                out += list(range(int(a), int(b) + 1)) if sep else [int(a)]
            else:
                return [part]           # rejected by the model with a clear message
        return out

    def set_value(self, v) -> None:
        super().set_value(", ".join(str(i) for i in v or []))


def choose_csv(parent: QtWidgets.QWidget, start: str) -> str:
    kinds = f"{tr('CSV files')} (*.csv *.txt);;{tr('All files')} (*)"
    return QtWidgets.QFileDialog.getOpenFileName(parent, tr("Choose a CSV file"), start, kinds)[0]


def choose_model(parent: QtWidgets.QWidget, start: str) -> str:
    kinds = f"{tr('3D models')} (*.obj *.stl *.OBJ *.STL)"
    return QtWidgets.QFileDialog.getOpenFileName(parent, tr("Choose a 3D model"), start, kinds)[0]


class PathEdit(QtWidgets.QWidget):
    """File name with a button. ``choose(parent, folder)`` asks for a file and returns its name, or nothing."""

    edited = Signal()

    def __init__(self, hint: str | None = None, choose=choose_csv, parent=None):
        super().__init__(parent)
        self._choose = choose
        self.line = TextEdit()
        self.line.setPlaceholderText(hint or tr("CSV file"))
        button = QtWidgets.QPushButton(tr("Browse"))
        row = QtWidgets.QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(self.line, 1)
        row.addWidget(button)
        self.line.edited.connect(self.edited)
        button.clicked.connect(self._browse)

    def _browse(self) -> None:
        start = str(Path(self.line.text()).parent) if self.line.text() else ""
        name = self._choose(self, start)
        if name:
            self.line.set_value(name)
            self.edited.emit()

    def get(self):
        return self.line.get() or None

    def set_value(self, v) -> None:
        self.line.set_value(v)


class VectorEdit(QtWidgets.QWidget):
    """Two or three numbers side by side with a small caption over each."""

    edited = Signal()

    def __init__(self, captions, suffix: str = "", parent=None):
        super().__init__(parent)
        grid = QtWidgets.QGridLayout(self)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(6)
        grid.setVerticalSpacing(1)
        self.cells = []
        for i, c in enumerate(captions):
            cap = QtWidgets.QLabel(c)
            cap.setObjectName("muted")
            cell = NumberEdit(suffix=suffix)
            cell.edited.connect(self.edited)
            cell.setAccessibleName(c)
            grid.addWidget(cap, 0, i)
            grid.addWidget(cell, 1, i)
            grid.setColumnStretch(i, 1)
            self.cells.append(cell)

    def get(self):
        return tuple(c.get() for c in self.cells)

    def set_value(self, v) -> None:
        for c, x in zip(self.cells, v):
            c.set_value(x)


class OptionalNumber(QtWidgets.QWidget):
    """Number that can be switched off, with a word for what happens then."""

    edited = Signal()

    def __init__(self, inner: NumberEdit, empty_text: str, fallback: float, parent=None):
        super().__init__(parent)
        self.box, self.inner = QtWidgets.QCheckBox(), inner
        self.note = QtWidgets.QLabel(empty_text)
        self.note.setObjectName("muted")
        self._fallback = fallback
        self.box.setToolTip(tr("Untick to use: {what}", what=empty_text))
        row = QtWidgets.QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(self.box)
        row.addWidget(inner, 1)
        row.addWidget(self.note, 1)
        self.box.toggled.connect(self._toggle)
        inner.edited.connect(self.edited)

    def _show(self, on: bool) -> None:
        self.inner.setVisible(on)
        self.note.setVisible(not on)

    def _toggle(self, on: bool) -> None:
        self._show(on)
        self.edited.emit()

    def get(self):
        return self.inner.get() if self.box.isChecked() else None

    def set_value(self, v) -> None:
        with QSignalBlocker(self.box):
            self.box.setChecked(v is not None)
        self.inner.set_value(self._fallback if v is None else v)
        self._show(v is not None)
