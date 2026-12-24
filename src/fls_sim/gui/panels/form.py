"""Forms generated from the pydantic models in :mod:`fls_sim.core.config`."""

from __future__ import annotations

import types
import typing
from typing import Any, Literal, Union

from annotated_types import Ge, Gt, Le, Lt
from PySide6 import QtWidgets
from PySide6.QtCore import Qt, Signal
from pydantic import BaseModel

from ..i18n import tr
from . import labels
from .editors import (BoolEdit, ChoiceEdit, IntegerText, IntListEdit, NumberEdit, OptionalNumber, PathEdit, TextEdit,
                      VectorEdit, choose_model, mark)

Path = tuple[str, ...]
_FALLBACK = {"spacing_m": 0.0075, "sound_speed_mps": 1500.0, "horizontal_sector_deg": 130.0, "vertical_beamwidth_deg": 20.0,
             "self_noise_db": 50.0, "range_step_m": 0.0125}


def _limits(meta) -> tuple[float | None, float | None]:
    low = high = None
    for m in meta:
        if isinstance(m, Ge):
            low = m.ge
        elif isinstance(m, Gt):
            low = m.gt + (1e-9 if abs(m.gt) < 1 else abs(m.gt) * 1e-9)
        elif isinstance(m, Le):
            high = m.le
        elif isinstance(m, Lt):
            high = m.lt - 1e-9
    return low, high


def make_editor(name: str, info) -> QtWidgets.QWidget:
    """Editor for one model field, with its limits, unit and tooltip."""
    ann, unit = info.annotation, (info.json_schema_extra or {}).get("unit", "")
    low, high = _limits(info.metadata)
    origin, args = typing.get_origin(ann), typing.get_args(ann)
    suffix = labels.short_unit(unit)
    if name == "seed":
        w: QtWidgets.QWidget = IntegerText()
    elif origin is Literal:
        w = ChoiceEdit(args)
    elif ann is bool:
        w = BoolEdit()
    elif ann in (int, float):
        w = NumberEdit(low, high, suffix, integer=ann is int)
    elif origin is tuple:
        w = VectorEdit([tr(a) for a in labels.AXES.get(name, [str(i + 1) for i in range(len(args))])], suffix)
    elif origin is list:
        w = IntListEdit()
    elif origin in (Union, types.UnionType) and float in args:
        w = OptionalNumber(NumberEdit(low, high, suffix), tr(labels.EMPTY.get(name, "off")), _FALLBACK.get(name, low or 0.0))
    elif name.endswith("_csv"):
        w = PathEdit()
    elif name == "mesh_file":
        w = PathEdit(tr(".obj or .stl file"), choose_model)
    else:
        w = TextEdit()
    tip = tr(info.description or "")
    if unit:
        tip += "\n" + tr("Unit: {unit}", unit=labels.unit(unit))
    if low is not None or high is not None:
        lo, hi = (None if q is None else f"{q:g}" for q in (low, high))
        tip += "\n" + (tr("Allowed: {low} to {high}", low=lo, high=hi) if lo and hi else
                       tr("At least {low}", low=lo) if lo else tr("At most {high}", high=hi))
    w.setToolTip(tip)
    w.setAccessibleName(labels.label(name))
    return w


class ModelForm(QtWidgets.QWidget):
    """Editors for one model and its nested models. ``root`` is the path of the model in the configuration."""

    edited = Signal(tuple, object)

    def __init__(self, model: type[BaseModel], root: Path, *, skip: tuple[str, ...] = (), parent=None):
        super().__init__(parent)
        self.root, self.editors = root, {}
        self._rows: dict[Path, tuple[QtWidgets.QFormLayout, QtWidgets.QWidget]] = {}
        self._form = QtWidgets.QFormLayout(self)
        self._form.setContentsMargins(14, 2, 14, 12)
        self._form.setHorizontalSpacing(10)
        self._form.setVerticalSpacing(6)
        self._form.setFieldGrowthPolicy(QtWidgets.QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        self._form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self._build(model, root, skip)

    def _build(self, model: type[BaseModel], path: Path, skip=()) -> None:
        nested = []
        for name, info in model.model_fields.items():
            if name in skip:
                continue
            if isinstance(info.annotation, type) and issubclass(info.annotation, BaseModel):
                nested.append((name, info.annotation))      # after the plain fields, under its own heading
            else:
                self._add((*path, name), make_editor(name, info))
        for name, sub in nested:
            self.add_heading({"pattern": tr("Element pattern"), "tvg": tr("Time-varying gain"), "adc": "ADC"}.get(
                name, labels.label(name)))
            self._build(sub, (*path, name))

    def add_heading(self, text: str) -> None:
        head = QtWidgets.QLabel(text)
        head.setObjectName("subheading")
        self._form.addRow(head)

    def add_model(self, model: type[BaseModel], path: Path, heading: str, skip=()) -> None:
        """Append another model of the configuration under a heading."""
        self.add_heading(heading)
        self._build(model, path, skip)

    def _add(self, path: Path, w: QtWidgets.QWidget) -> None:
        text = labels.label(path[-1])
        if isinstance(w, (VectorEdit, PathEdit)):
            holder = QtWidgets.QWidget()
            col = QtWidgets.QVBoxLayout(holder)
            col.setContentsMargins(0, 2, 0, 2)
            col.setSpacing(1)
            cap = QtWidgets.QLabel(text)
            cap.setToolTip(w.toolTip())
            col.addWidget(cap)
            col.addWidget(w)
            self._form.addRow(holder)
            row = holder
        else:
            cap = QtWidgets.QLabel(text)
            cap.setToolTip(w.toolTip())
            cap.setBuddy(w)
            self._form.addRow(cap, w)
            row = w
        self.editors[path] = w
        self._rows[path] = (self._form, row)
        w.edited.connect(lambda p=path: self._on_edit(p))

    def _on_edit(self, path: Path) -> None:
        self.refresh_visibility()
        self.edited.emit(path, self.editors[path].get())

    def refresh_visibility(self) -> None:
        for path, (_, row) in self._rows.items():
            rule = labels.SHOW_WHEN.get(path)
            if rule and rule[0] in self.editors:
                on = self.editors[rule[0]].get() in rule[1]
                # A field also hides when the choice that controls it is hidden.
                parent = labels.SHOW_WHEN.get(rule[0])
                if parent and parent[0] in self.editors:
                    on = on and self.editors[parent[0]].get() in parent[1]
                hide = labels.HIDE_WHEN.get(path)
                if hide:
                    on = on and any(self.editors[q].get() != v for q, v in hide.items())
                self._form.setRowVisible(row, on)

    def load(self, data: dict[str, Any], root: Path | None = None) -> None:
        """Fill the editors from nested dictionaries without emitting signals."""
        root = self.root if root is None else root
        for path, w in self.editors.items():
            if path[:len(root)] != root:
                continue
            node: Any = data
            for key in path[len(root):]:
                node = node[key]
            w.set_value(node)
        self.refresh_visibility()

    def show_problem(self, path: Path | None, message: str | None) -> bool:
        """Outline one editor, or clear all with ``path`` None. True if the path has an editor here."""
        if path is None:
            for w in self.editors.values():
                for q in (w, *w.findChildren(QtWidgets.QWidget)):
                    mark(q, None)
            return True
        for n in range(len(path), 0, -1):
            w = self.editors.get(path[:n])
            if w is not None:
                inner = w.cells if isinstance(w, VectorEdit) else [w.inner] if isinstance(w, OptionalNumber) else \
                    [w.line] if isinstance(w, PathEdit) else [w]
                for q in inner:
                    mark(q, message)
                return True
        return False
