"""Target list with add, duplicate and delete, and an editor for the selected target."""

from __future__ import annotations

from typing import Any

from PySide6 import QtWidgets
from PySide6.QtCore import QSignalBlocker, Qt, Signal

from ...core.config.models import TargetConfig
from ..i18n import tr
from .form import ModelForm, Path

COLUMNS = ("ID", "North", "East", "Depth", "TS (dB)")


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
        self.copy_button = QtWidgets.QPushButton(tr("Duplicate"))
        self.delete_button = QtWidgets.QPushButton(tr("Delete"))
        row = QtWidgets.QHBoxLayout()
        for b in (self.add_button, self.copy_button, self.delete_button):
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
        # A point has no surface to spread highlights on.
        if path[-1] == "shape" and value == "point" and t["echo_model"] != "point":
            t["echo_model"] = "point"
            self.form.load(t)
        with QSignalBlocker(self.table):
            self._write_row(self.row)
        self.edited.emit()

    def _new_id(self) -> str:
        used, n = {t["id"] for t in self.items}, len(self.items) + 1
        while f"T{n}" in used:
            n += 1
        return f"T{n}"

    def add(self) -> None:
        pos = list(self.anchor)
        pos[1] += 5.0 * len(self.items)          # beside earlier targets, not on top of them
        t = TargetConfig(id=self._new_id(), position_ned_m=tuple(pos)).model_dump()
        t["name"] = t["id"]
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
