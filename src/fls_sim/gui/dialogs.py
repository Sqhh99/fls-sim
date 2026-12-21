"""Export dialog."""

from __future__ import annotations

from pathlib import Path

from PySide6 import QtWidgets
from PySide6.QtCore import QSettings

from ..core.config.models import OutputConfig
from .i18n import tr
from .state import Results


class ExportDialog(QtWidgets.QDialog):
    """Format, data type, byte order, signals and folder, with the size it will take."""

    def __init__(self, results: Results, settings: QSettings, parent=None):
        super().__init__(parent)
        self.results, self.settings = results, settings
        self.setWindowTitle(tr("Export raw data"))
        out = results.cfg.output
        self.mat = QtWidgets.QCheckBox("MATLAB (.mat)")
        self.bin = QtWidgets.QCheckBox(tr("Raw binary (.bin with a JSON header)"))
        self.mat.setChecked("mat" in out.formats)
        self.bin.setChecked("bin" in out.formats)
        self.dtype = QtWidgets.QComboBox()
        self.dtype.addItem(tr("float32, volts"), "float32")
        self.dtype.addItem(tr("int32, ADC codes"), "int32")
        self.dtype.setCurrentIndex(self.dtype.findData(out.dtype))
        self.endian = QtWidgets.QComboBox()
        self.endian.addItem(tr("Little endian"), "little")
        self.endian.addItem(tr("Big endian"), "big")
        self.endian.setCurrentIndex(self.endian.findData(out.endian))
        self.passband = QtWidgets.QCheckBox(tr("Real passband"))
        self.passband.setChecked(out.passband)
        self.iq = QtWidgets.QCheckBox(tr("Complex baseband (IQ)"))
        has_iq = results.ping.iq is not None
        self.iq.setChecked(out.iq and has_iq)
        self.iq.setEnabled(has_iq)
        self.folder = QtWidgets.QLineEdit(str(settings.value("export_folder", "") or Path.home() / "fls_sim_output"))
        browse = QtWidgets.QPushButton(tr("Browse"))
        browse.clicked.connect(self._browse)
        line = QtWidgets.QHBoxLayout()
        line.addWidget(self.folder, 1)
        line.addWidget(browse)
        form = QtWidgets.QFormLayout()
        form.setHorizontalSpacing(14)
        form.setVerticalSpacing(8)
        for name, a, b in ((tr("Format"), self.mat, self.bin), (tr("Signals"), self.passband, self.iq)):
            box = QtWidgets.QVBoxLayout()
            box.setSpacing(3)
            box.addWidget(a)
            box.addWidget(b)
            form.addRow(name, box)
        form.addRow(tr("Data type"), self.dtype)
        form.addRow(tr("Byte order (.bin)"), self.endian)
        form.addRow(tr("Folder"), line)
        self.info = QtWidgets.QLabel()
        self.info.setObjectName("muted")
        self.info.setWordWrap(True)
        self.buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Cancel)
        self.go = self.buttons.addButton(tr("Export"), QtWidgets.QDialogButtonBox.ButtonRole.AcceptRole)
        self.buttons.accepted.connect(self._accept)
        self.buttons.rejected.connect(self.reject)
        col = QtWidgets.QVBoxLayout(self)
        col.setSpacing(14)
        col.addLayout(form)
        col.addWidget(self.info)
        col.addWidget(self.buttons)
        self.setMinimumWidth(520)
        for w in (self.mat, self.bin, self.passband, self.iq):
            w.toggled.connect(self._update)
        self.folder.textChanged.connect(self._update)
        self._update()

    def _browse(self) -> None:
        name = QtWidgets.QFileDialog.getExistingDirectory(self, tr("Choose a folder"), self.folder.text())
        if name:
            self.folder.setText(name)

    def size_mb(self) -> float:
        p = self.results.ping
        one = p.adc.size * 4 * self.passband.isChecked()
        if self.iq.isChecked() and p.iq is not None:
            one += p.iq.size * 8
        return one * (self.mat.isChecked() + self.bin.isChecked()) / 1e6

    def _update(self, *_) -> None:
        self.endian.setEnabled(self.bin.isChecked())
        problem = tr("Choose at least one format.") if not (self.mat.isChecked() or self.bin.isChecked()) else \
            tr("Choose at least one signal.") if not (self.passband.isChecked() or self.iq.isChecked()) else \
            tr("Choose a folder.") if not self.folder.text().strip() else ""
        self.go.setEnabled(not problem)
        if problem:
            self.info.setText(problem)
            return
        text = tr("About {mb:.0f} MB. ground_truth.json and config.yaml are always included.", mb=self.size_mb())
        folder = Path(self.folder.text())
        if any((folder / n).exists() for n in ("ping.mat", "ping.bin")):
            text += " " + tr("This folder already holds a ping, which will be replaced.")
        self.info.setText(text)

    def options(self) -> OutputConfig:
        return OutputConfig(folder=self.folder.text().strip(),
                            formats=[f for f, w in (("mat", self.mat), ("bin", self.bin)) if w.isChecked()],
                            dtype=self.dtype.currentData(), endian=self.endian.currentData(),
                            passband=self.passband.isChecked(), iq=self.iq.isChecked())

    def _accept(self) -> None:
        self.settings.setValue("export_folder", self.folder.text().strip())
        self.accept()
