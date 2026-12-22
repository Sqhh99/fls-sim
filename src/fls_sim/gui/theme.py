"""Light theme shared by widgets and plots."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pyqtgraph as pg
from PySide6 import QtGui, QtWidgets

BACKGROUND, SURFACE, BORDER = "#f4f6f8", "#ffffff", "#d5dae1"
TEXT, MUTED = "#1d2530", "#596473"
ACCENT, ACCENT_SOFT = "#0b63ce", "#e3eefb"
GOOD, WARNING, BAD = "#1a7f37", "#8a5a00", "#b42318"
TARGET, SHADOW, SONAR = "#c2410c", "#39424e", "#0b63ce"
TRACE = "#0b63ce"
# Lines that are told apart by color: a fixed order that stays distinct with color vision deficiencies.
SERIES = ("#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647")

_CHEVRON = (Path(__file__).parent / "assets" / "chevron.svg").as_posix()

STYLE = f"""
QMainWindow, QDialog {{ background: {BACKGROUND}; }}
QWidget {{ color: {TEXT}; }}
QToolBar {{ background: {SURFACE}; border: 0; border-bottom: 1px solid {BORDER}; padding: 5px 8px; spacing: 6px; }}
QToolBar QToolButton, QPushButton {{
    background: {SURFACE}; border: 1px solid {BORDER}; border-radius: 5px; padding: 5px 12px; }}
QToolBar QToolButton:hover, QPushButton:hover {{ border-color: {ACCENT}; }}
QToolBar QToolButton:disabled, QPushButton:disabled {{ color: #9aa3ae; background: {BACKGROUND}; }}
QToolButton#primary {{ background: {ACCENT}; border-color: {ACCENT}; color: white; font-weight: 600; }}
QToolButton#primary:disabled {{ background: #a9c6ea; border-color: #a9c6ea; color: white; }}
QPushButton#primary {{ background: {ACCENT}; border-color: {ACCENT}; color: white; font-weight: 600; }}
QPushButton#primary:disabled {{ background: #a9c6ea; border-color: #a9c6ea; color: white; }}
QTreeWidget {{ background: {SURFACE}; border: 0; selection-background-color: {ACCENT_SOFT}; selection-color: {TEXT}; }}
QToolButton#sectionHeader {{ background: transparent; border: 0; padding: 8px 6px; font-weight: 600; text-align: left; }}
QToolButton#sectionHeader:hover {{ color: {ACCENT}; }}
QFrame#section {{ background: {SURFACE}; border: 0; border-bottom: 1px solid {BORDER}; }}
QScrollArea {{ border: 0; background: {SURFACE}; }}
QWidget#surface {{ background: {SURFACE}; }}
QTabWidget::pane {{ border: 0; border-top: 1px solid {BORDER}; background: {SURFACE}; }}
QTabBar::tab {{ padding: 8px 16px; color: {MUTED}; background: transparent; border: 0; border-bottom: 3px solid transparent; }}
QTabBar::tab:selected {{ color: {TEXT}; font-weight: 600; border-bottom-color: {ACCENT}; }}
QLineEdit, QAbstractSpinBox, QComboBox, QPlainTextEdit, QTableWidget {{
    background: {SURFACE}; border: 1px solid {BORDER}; border-radius: 4px; padding: 2px 5px;
    selection-background-color: {ACCENT}; selection-color: white; }}
QComboBox::drop-down {{ border: 0; width: 20px; }}
QComboBox::down-arrow {{ image: url({_CHEVRON}); width: 12px; height: 12px; }}
QComboBox QAbstractItemView {{ background: {SURFACE}; border: 1px solid {BORDER}; selection-background-color: {ACCENT_SOFT};
    selection-color: {TEXT}; outline: 0; }}
QLineEdit:focus, QAbstractSpinBox:focus, QComboBox:focus {{ border-color: {ACCENT}; }}
QLineEdit:disabled, QAbstractSpinBox:disabled, QComboBox:disabled {{ background: {BACKGROUND}; color: #9aa3ae; }}
*[invalid="true"] {{ border: 1px solid {BAD}; background: #fdf0ee; }}
QHeaderView::section {{ background: {BACKGROUND}; border: 0; border-bottom: 1px solid {BORDER}; padding: 4px 6px; font-weight: 600; }}
QTableWidget {{ gridline-color: #e8ebef; padding: 0; }}
QTableWidget::item:selected {{ background: {ACCENT_SOFT}; color: {TEXT}; }}
QLabel#subheading {{ color: {MUTED}; font-weight: 600; padding-top: 6px; }}
QLabel#muted {{ color: {MUTED}; }}
QLabel#stale {{ color: {WARNING}; }}
QLabel#problem {{ color: {BAD}; background: #fdf0ee; border-top: 1px solid {BORDER}; padding: 6px 10px; }}
QProgressBar {{ border: 1px solid {BORDER}; border-radius: 5px; background: {BACKGROUND}; height: 10px; text-align: center; }}
QProgressBar::chunk {{ background: {ACCENT}; border-radius: 4px; }}
QSplitter::handle {{ background: {BORDER}; }}
"""


def apply(app: QtWidgets.QApplication) -> None:
    """Light palette on every platform, also when the desktop uses a dark theme."""
    app.setStyle("Fusion")
    p = QtGui.QPalette()
    role = QtGui.QPalette.ColorRole
    for r, c in ((role.Window, BACKGROUND), (role.Base, SURFACE), (role.AlternateBase, BACKGROUND), (role.Button, SURFACE),
                 (role.WindowText, TEXT), (role.Text, TEXT), (role.ButtonText, TEXT), (role.ToolTipBase, SURFACE),
                 (role.ToolTipText, TEXT), (role.Highlight, ACCENT), (role.HighlightedText, "#ffffff"),
                 (role.PlaceholderText, "#7d8794")):
        p.setColor(r, QtGui.QColor(c))
    for r in (role.WindowText, role.Text, role.ButtonText):
        p.setColor(QtGui.QPalette.ColorGroup.Disabled, r, QtGui.QColor("#9aa3ae"))
    app.setPalette(p)
    app.setStyleSheet(STYLE)
    pg.setConfigOptions(background=SURFACE, foreground=MUTED, antialias=False, imageAxisOrder="row-major")


def colormaps() -> dict[str, pg.ColorMap]:
    """Color maps offered for sonar images, in menu order."""
    amber = pg.ColorMap(np.linspace(0, 1, 5), np.array(
        [[8, 6, 4], [77, 38, 10], [168, 92, 20], [240, 176, 66], [255, 246, 214]], np.ubyte))
    return {"Viridis": pg.colormap.get("viridis"), "Amber": amber, "Inferno": pg.colormap.get("inferno"),
            "Cividis": pg.colormap.get("cividis"), "Gray": pg.colormap.get("CET-L1")}


def pen(color: str, width: float = 1.0, dash: bool = False) -> QtGui.QPen:
    from PySide6.QtCore import Qt

    return pg.mkPen(color, width=width, style=Qt.PenStyle.DashLine if dash else Qt.PenStyle.SolidLine)
