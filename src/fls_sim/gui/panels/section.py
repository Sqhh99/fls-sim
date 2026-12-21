"""Collapsible section with a clickable header."""

from __future__ import annotations

from PySide6 import QtWidgets
from PySide6.QtCore import Qt


class Section(QtWidgets.QFrame):
    def __init__(self, title: str, content: QtWidgets.QWidget, *, expanded: bool = False, parent=None):
        super().__init__(parent)
        self.setObjectName("section")
        self.title, self.content = title, content
        self.header = QtWidgets.QToolButton()
        self.header.setObjectName("sectionHeader")
        self.header.setText(title)
        self.header.setCheckable(True)
        self.header.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.header.setSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding, QtWidgets.QSizePolicy.Policy.Fixed)
        self.header.toggled.connect(self._toggle)
        col = QtWidgets.QVBoxLayout(self)
        col.setContentsMargins(4, 0, 0, 0)
        col.setSpacing(0)
        col.addWidget(self.header)
        col.addWidget(content)
        self.header.setChecked(expanded)
        self._toggle(expanded)

    def _toggle(self, on: bool) -> None:
        self.header.setArrowType(Qt.ArrowType.DownArrow if on else Qt.ArrowType.RightArrow)
        self.content.setVisible(on)

    def expand(self) -> None:
        self.header.setChecked(True)
