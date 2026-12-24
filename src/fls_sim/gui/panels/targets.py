"""Target list with add, duplicate and delete, and an editor for the selected target."""

from __future__ import annotations

from pathlib import Path as FilePath
from typing import Any

from PySide6 import QtWidgets
from PySide6.QtCore import QSignalBlocker, Qt, Signal

from ...core.api import LIBRARY, MeshError, inspect_model
from ...core.config.models import TargetConfig
from ..i18n import tr, tr_message
from .editors import choose_model
from .form import ModelForm, Path
from .labels import choice

COLUMNS = ("ID", "North", "East", "Depth", "TS (dB)")
SIMPLE = ("point", "sphere", "box", "cylinder")
# Fields of a model file that change its proportions.
_MODEL_FIELDS = {"mesh_file", "mesh_forward", "mesh_up", "mesh_fit", "dimensions_m"}


class TargetPanel(QtWidgets.QWidget):
    """Edits a list of target dictionaries in place."""

    edited = Signal()
    selected = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.items: list[dict[str, Any]] = []
        self.anchor = (50.0, 0.0, 10.0)       # where a new target goes when the list is empty
        self.table = QtWidgets.QTableWidget(0, len(COLUMNS))
        self.table.setHorizontalHeaderLabels([tr(c) for c in COLUMNS])
        self.table.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QtWidgets.QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QtWidgets.QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(24)
        self.table.horizontalHeader().setSectionResizeMode(QtWidgets.QHeaderView.ResizeMode.Stretch)
        self.table.setFixedHeight(150)
        self.table.setAccessibleName(tr("Targets"))
        self.add_button = QtWidgets.QPushButton(tr("Add"))
        self.add_button.setToolTip(tr("Add a point target"))
        self.library_button = QtWidgets.QPushButton(tr("Library"))
        self.library_button.setToolTip(tr("Add a fish, a ship, a diver, a simple solid or your own 3D model"))
        self.library_button.setMenu(self._library_menu())
        self.copy_button = QtWidgets.QPushButton(tr("Duplicate"))
        self.delete_button = QtWidgets.QPushButton(tr("Delete"))
        row = QtWidgets.QHBoxLayout()
        row.setSpacing(6)
        for b in (self.add_button, self.library_button, self.copy_button, self.delete_button):
            row.addWidget(b)
        row.addStretch(1)
        self.form = ModelForm(TargetConfig, ("target",))
        self.form.layout().setContentsMargins(0, 4, 0, 0)
        col = QtWidgets.QVBoxLayout(self)
        col.setContentsMargins(14, 2, 14, 12)
        col.setSpacing(8)
        col.addWidget(self.table)
        col.addLayout(row)
        col.addWidget(self.form)
        self.table.itemSelectionChanged.connect(self._on_select)
        self.add_button.clicked.connect(self.add)
        self.copy_button.clicked.connect(self.duplicate)
        self.delete_button.clicked.connect(self.delete)
        self.form.edited.connect(self._on_edit)

    @property
    def row(self) -> int:
        rows = self.table.selectionModel().selectedRows()
        return rows[0].row() if rows else -1

    def load(self, items: list[dict[str, Any]], select: int = 0) -> None:
        self.items = items
        self._refill(min(select, len(items) - 1))

    def _refill(self, select: int) -> None:
        with QSignalBlocker(self.table):
            self.table.setRowCount(len(self.items))
            for i in range(len(self.items)):
                self._write_row(i)
            self.table.clearSelection()
            if select >= 0:
                self.table.selectRow(select)
        self._on_select()

    def _write_row(self, i: int) -> None:
        t = self.items[i]
        for j, v in enumerate((t["id"], *(f"{q:g}" for q in t["position_ned_m"]), f"{t['target_strength_db']:g}")):
            cell = QtWidgets.QTableWidgetItem(v)
            if j:
                cell.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            cell.setToolTip(t.get("name") or t["id"])
            self.table.setItem(i, j, cell)

    def _on_select(self) -> None:
        i = self.row
        on = i >= 0
        self.form.setVisible(on)
        self.copy_button.setEnabled(on)
        self.delete_button.setEnabled(on)
        if on:
            self.form.load(self.items[i])
            self.selected.emit(self.items[i]["id"])

    def select_id(self, target_id: str) -> None:
        for i, t in enumerate(self.items):
            if t["id"] == target_id:
                self.table.selectRow(i)

    def _on_edit(self, path: Path, value: Any) -> None:
        t = self.items[self.row]
        t[path[-1]] = value
        if path[-1] == "shape":
            self._change_shape(t, value)
        elif t["shape"] == "mesh" and path[-1] in _MODEL_FIELDS:
            self._follow_model(t)
        with QSignalBlocker(self.table):
            self._write_row(self.row)
        self.edited.emit()

    def _change_shape(self, t: dict[str, Any], shape: str) -> None:
        """Bring the fields that belong to the shape in line. Position, motion and target strength stay."""
        if shape in LIBRARY:
            t["dimensions_m"], t["echo_model"] = LIBRARY[shape].dimensions_m, LIBRARY[shape].echo_model
        elif shape == "point":
            t["echo_model"] = "point"               # a point has no surface to spread highlights on
        elif shape == "mesh":
            t["echo_model"] = "highlights"
        if shape != "mesh":
            t["mesh_file"] = None
        self.form.load(t)

    def _follow_model(self, t: dict[str, Any]) -> None:
        """Show the width and height that a model gets when its length sets the size."""
        if t["mesh_fit"] != "length" or not t["mesh_file"]:
            return
        try:
            length, *others = inspect_model(t["mesh_file"], t["mesh_forward"], t["mesh_up"]).size
        except MeshError:
            return                                  # the panel reports it
        if length > 0:
            k = t["dimensions_m"][0] / length
            t["dimensions_m"] = (t["dimensions_m"][0], *(max(float(f"{q * k:.4g}"), 1e-6) for q in others))
            for cell, v in zip(self.form.editors["target", "dimensions_m"].cells[1:], t["dimensions_m"][1:]):
                cell.set_value(v)

    def model_problems(self) -> list[tuple[int, str]]:
        """Row and reason for every model file that cannot be used."""
        out = []
        for i, t in enumerate(self.items):
            if t["shape"] == "mesh" and t["mesh_file"]:
                try:
                    inspect_model(t["mesh_file"], t["mesh_forward"], t["mesh_up"])
                except MeshError as exc:
                    out.append((i, tr_message(str(exc))))
        return out

    def _new_id(self) -> str:
        used, n = {t["id"] for t in self.items}, len(self.items) + 1
        while f"T{n}" in used:
            n += 1
        return f"T{n}"

    def _library_menu(self) -> QtWidgets.QMenu:
        menu = QtWidgets.QMenu(self)
        menu.setToolTipsVisible(True)
        for shape in (*LIBRARY, None, *SIMPLE, None):
            if shape is None:
                menu.addSeparator()
                continue
            act = menu.addAction(choice(shape))
            act.setData(shape)
            if shape in LIBRARY:
                act.setToolTip(tr(LIBRARY[shape].summary))
            act.triggered.connect(lambda *_, s=shape: self.add_shape(s))
        self.import_action = menu.addAction(tr("Import a 3D model..."))
        self.import_action.triggered.connect(self.import_model)
        return menu

    def add(self) -> None:
        self.add_shape("point")

    def import_model(self) -> None:
        """Ask for a model file and add it at a plausible size."""
        name = choose_model(self, "")
        if not name:
            return
        QtWidgets.QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            length, width, height = inspect_model(name).size
            problem = "" if length > 0 else tr("The model has no length along its forward axis.")
        except MeshError as exc:
            problem = tr_message(str(exc))
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
        if problem:
            QtWidgets.QMessageBox(QtWidgets.QMessageBox.Icon.Warning, tr("Could not import the model"), problem, parent=self).open()
            return
        # Files do not say their unit. Take meters, else millimeters, else make it one meter long.
        k = next((q for q in (1.0, 1e-3) if 0.05 <= length * q <= 200), 1 / length)
        self.add_shape("mesh", mesh_file=str(FilePath(name)), name=FilePath(name).stem, echo_model="highlights",
                       dimensions_m=tuple(max(float(f"{q * k:.4g}"), 1e-6) for q in (length, width, height)))

    def add_shape(self, shape: str, **fields) -> None:
        """Add a target of one type, with the size and strength from the catalog if it is a built-in one."""
        pos = list(self.anchor)
        pos[1] += 5.0 * len(self.items)          # beside earlier targets, not on top of them
        t = TargetConfig(id=self._new_id(), position_ned_m=tuple(pos), shape=shape, **fields).model_dump()
        t["name"] = t["name"] or (choice(shape) if shape in LIBRARY else t["id"])
        self.items.append(t)
        self._refill(len(self.items) - 1)
        self.edited.emit()

    def duplicate(self) -> None:
        t = {**self.items[self.row]}
        t["id"] = self._new_id()
        n, e, d = t["position_ned_m"]
        t["position_ned_m"] = (n, e + 5.0, d)
        self.items.insert(self.row + 1, t)
        self._refill(self.row + 1)
        self.edited.emit()

    def delete(self) -> None:
        i = self.row
        if i >= 0:
            del self.items[i]
            self._refill(min(i, len(self.items) - 1))
            self.edited.emit()
