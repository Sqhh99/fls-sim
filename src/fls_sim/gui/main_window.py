"""Main window: configuration on the left, five tabs in the center, status and log below."""

from __future__ import annotations

import time
from functools import partial
from pathlib import Path

import psutil
from PySide6 import QtCore, QtGui, QtWidgets
from PySide6.QtCore import QSettings, Qt, QTimer, Signal, Slot

from .. import __version__
from ..core.api import ALGORITHMS, CancelToken, ConfigError, SimConfig, export, load_config, save_config, warm_up
from ..core.config.presets import PRESETS
from . import tasks
from .dialogs import ExportDialog
from .i18n import LANGUAGES, tr, tr_message
from .panels.config_panel import ConfigPanel
from .state import AppState, Results
from .views.compare import CompareView
from .views.imaging import ImagingView, check_cells
from .views.scene import SceneView
from .views.scene3d import Scene3DView
from .views.waveform import WaveformView
from .workers import LatestJob, TaskRunner

RUN, VERIFY, GOLDEN, EXPORT = "Simulation", "Verification", "Golden reference checks", "Export"
COMPARE, MATLAB = "Comparison", "MATLAB export"
CLOSE_LIMIT_S = 3.0        # longest wait for background work when the window closes


def _config_filter() -> str:
    return f"{tr('Configuration')} (*.yaml *.yml *.json);;{tr('All files')} (*)"


class MainWindow(QtWidgets.QMainWindow):
    closed = Signal()                 # the window is gone and the background work has ended or was given up
    _compared = Signal(object)        # tasks.Compared, emitted by the worker

    def __init__(self, cfg: SimConfig | None = None, path: Path | None = None, *, settings: QSettings | None = None,
                 warm: bool = True):
        super().__init__()
        self.settings = settings or QSettings("fls-sim", "fls-sim")
        self.state = AppState(cfg or PRESETS["baseline"](), self)
        self.path = path
        self._saved = self.state.cfg
        self.runner = TaskRunner(self)
        self._closed = False
        self._process = psutil.Process()
        self.resize(1380, 880)
        self.setMinimumSize(980, 620)

        self.panel = ConfigPanel(self.state)
        self.scene = SceneView(self.state)
        self.waveforms = WaveformView(self.state)
        self.imaging = ImagingView(self.state)
        self.compare_view = CompareView(self.state)
        self.scene3d = Scene3DView(self.state)
        self.tabs = QtWidgets.QTabWidget()
        self.tabs.addTab(self.scene, tr("Scene"))
        self.tabs.addTab(self.scene3d, tr("3D scene"))
        self.tabs.addTab(self.waveforms, tr("Waveforms"))
        self.tabs.addTab(self.imaging, tr("Imaging"))
        self.tabs.addTab(self.compare_view, tr("Compare"))
        self.log_box = QtWidgets.QPlainTextEdit(readOnly=True)
        self.log_box.setMaximumBlockCount(5000)
        self.log_box.setAccessibleName(tr("Log"))
        self.log_box.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)

        self.sides = QtWidgets.QSplitter(Qt.Orientation.Horizontal)
        self.sides.addWidget(self.panel)
        self.sides.addWidget(self.tabs)
        self.sides.setStretchFactor(1, 1)
        self.sides.setSizes([360, 1020])
        self.sides.setChildrenCollapsible(False)
        self.stack = QtWidgets.QSplitter(Qt.Orientation.Vertical)
        self.stack.addWidget(self.sides)
        self.stack.addWidget(self.log_box)
        self.stack.setStretchFactor(0, 1)
        self.stack.setSizes([760, 92])
        self.setCentralWidget(self.stack)
        self._build_actions()
        self._build_status()

        self.panel.validityChanged.connect(self._refresh_actions)
        self.panel.targets.selected.connect(self.scene.set_selected)
        self.panel.targets.selected.connect(self.scene3d.set_selected)
        self.scene.targetClicked.connect(self._target_clicked)
        self.scene3d.targetClicked.connect(self._target_clicked)
        self.scene.job.done.connect(self.scene3d.set_preview)
        self.compare_view.runRequested.connect(self.compare)
        self.compare_view.matlabRequested.connect(self.export_matlab)
        self.compare_view.parameterEdited.connect(self.panel.set_value)
        self.compare_view.imageReady.connect(lambda q: self.scene3d.add_image(q.cfg, q.ping, q.image, q.display))
        self._compared.connect(self._image_ready)
        self.state.configChanged.connect(self._config_changed)
        self.state.resultsChanged.connect(self._refresh_actions)
        self.state.staleChanged.connect(self.stale.setVisible)
        self.runner.started.connect(self._task_started)
        self.runner.progress.connect(self._task_progress)
        self.runner.finished.connect(self._task_finished)
        row = self.panel.targets.row
        if row >= 0:
            self.scene.set_selected(self.panel.targets.items[row]["id"])
            self.scene3d.set_selected(self.panel.targets.items[row]["id"])
        self._restore_layout()
        self._config_changed(self.state.cfg)
        self._refresh_actions()
        self.log(tr("FLS simulator {version}. Edit the scene on the left, then press Run or Verify.", version=__version__))

        self.warmer = LatestJob(self)
        self.warmer.done.connect(self._warmed)
        self._stop_warming = CancelToken()
        if warm:
            self.log(tr("Preparing the simulation kernels in the background. The first start on a machine takes longer."))
            self.warmer.submit(partial(warm_up, self._stop_warming))

    # ------------------------------------------------------------------ construction

    def _action(self, name: str, slot, shortcut=None, tip: str = "") -> QtGui.QAction:
        a = QtGui.QAction(name, self)
        a.triggered.connect(lambda *_: slot())
        if shortcut:
            a.setShortcut(shortcut)
            tip = f"{tip or name} ({a.shortcut().toString()})"
        a.setToolTip(tip or name)
        return a

    def _build_actions(self) -> None:
        key = QtGui.QKeySequence.StandardKey
        self.act_open = self._action(tr("Open config"), self.open_config, key.Open,
                                     tr("Open a YAML or JSON configuration"))
        self.act_save = self._action(tr("Save config"), self.save_config, key.Save, tr("Save the configuration"))
        self.act_save_as = self._action(tr("Save config as..."), self.save_config_as, key.SaveAs)
        self.act_run = self._action(tr("Run"), self.run, "F5", tr("Simulate one ping"))
        self.act_verify = self._action(tr("Verify"), self.verify, "F6", tr(
            "Matched filter, beamform and measure every target; simulates first if needed"))
        self.act_compare = self._action(tr("Compare"), self.compare, "F7", tr(
            "Image the same ping with every algorithm ticked in the Compare tab; simulates first if needed"))
        self.act_matlab = self._action(tr("Export MATLAB code..."), self.export_matlab, None, tr(
            "Write the algorithms as MATLAB files together with the data of this ping"))
        self.act_golden = self._action(tr("Golden reference checks"), self.golden, "Ctrl+F6",
                                       tr("Test this array and pulse against theory; takes a minute or more"))
        self.act_cancel = self._action(tr("Cancel"), self.cancel, "Esc", tr("Stop the running task"))
        self.act_export = self._action(tr("Export"), self.export, "Ctrl+E", tr("Write raw data and ground truth"))
        self.act_quit = self._action(tr("Quit"), self.close, key.Quit)

        file = self.menuBar().addMenu(tr("File"))
        file.addAction(self.act_open)
        scenarios = file.addMenu(tr("New from scenario"))
        for name in PRESETS:
            scenarios.addAction(self._action(tr(name.replace("_", " ").capitalize()), partial(self.load_preset, name)))
        file.addActions([self.act_save, self.act_save_as])
        file.addSeparator()
        file.addActions([self.act_export, self.act_matlab])
        file.addSeparator()
        file.addAction(self.act_quit)
        task = self.menuBar().addMenu(tr("Run"))
        task.addActions([self.act_run, self.act_verify, self.act_compare, self.act_golden])
        task.addSeparator()
        task.addAction(self.act_cancel)
        self._build_language_menu()

        bar = QtWidgets.QToolBar("Main", movable=False)
        bar.setObjectName("toolbar")
        bar.setContextMenuPolicy(Qt.ContextMenuPolicy.PreventContextMenu)
        self.addToolBar(bar)
        bar.addActions([self.act_open, self.act_save])
        gap = QtWidgets.QWidget()
        gap.setFixedWidth(18)
        bar.addWidget(gap)
        bar.addAction(self.act_run)
        bar.widgetForAction(self.act_run).setObjectName("primary")
        bar.addAction(self.act_verify)
        bar.addAction(self.act_compare)
        bar.addAction(self.act_golden)
        bar.addAction(self.act_cancel)
        stretch = QtWidgets.QWidget()
        stretch.setSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding, QtWidgets.QSizePolicy.Policy.Preferred)
        bar.addWidget(stretch)
        bar.addAction(self.act_export)

    def _build_language_menu(self) -> None:
        # The English word stays visible, so the menu can be found from any language.
        menu = self.menuBar().addMenu("Language" if tr("Language") == "Language" else f"{tr('Language')} (Language)")
        self.languages = QtGui.QActionGroup(self)
        chosen = str(self.settings.value("language", "") or "")
        for code, name in {"": tr("System default"), **LANGUAGES}.items():
            a = self._action(name, partial(self.choose_language, code))
            a.setCheckable(True)
            a.setChecked(code == chosen)
            a.setData(code)
            self.languages.addAction(a)
            menu.addAction(a)

    def choose_language(self, code: str) -> None:
        """Remember the language. Every text is created with its widget, so it applies from the next start."""
        self.settings.setValue("language", code)
        text = tr("The new language is used the next time you start the program.")
        self.log(text)
        QtWidgets.QMessageBox(QtWidgets.QMessageBox.Icon.Information, tr("Language"), text, parent=self).open()

    def _build_status(self) -> None:
        bar = self.statusBar()
        bar.setSizeGripEnabled(False)
        bar.setContentsMargins(8, 0, 10, 0)
        self.progress = QtWidgets.QProgressBar()
        self.progress.setRange(0, 1000)
        self.progress.setTextVisible(False)
        self.progress.setFixedWidth(220)
        self.progress.setAccessibleName(tr("Progress"))
        self.stage = QtWidgets.QLabel(tr("Ready"))
        self.stale = QtWidgets.QLabel(tr("Results are from an earlier configuration"))
        self.stale.setObjectName("stale")
        self.stale.hide()
        self.elapsed = QtWidgets.QLabel()
        self.memory = QtWidgets.QLabel()
        bar.addWidget(self.progress)
        bar.addWidget(self.stage, 1)
        for w in (self.stale, self.elapsed, self.memory):
            bar.addPermanentWidget(w)
        self.clock = QTimer(self, interval=200)
        self.clock.timeout.connect(self._tick)
        self.clock.start()
        self._tick()

    def _restore_layout(self) -> None:
        for name, w in (("geometry", self), ("sides", self.sides), ("stack", self.stack)):
            v = self.settings.value(f"layout/{name}")
            if isinstance(v, QtCore.QByteArray) and not v.isEmpty():
                (w.restoreGeometry if w is self else w.restoreState)(v)

    # ------------------------------------------------------------------ status

    def log(self, line: str) -> None:
        self.log_box.appendPlainText(f"{time.strftime('%H:%M:%S')}  {line}")

    @Slot()
    def _tick(self) -> None:
        self.memory.setText(tr("Memory {mb:,.0f} MB", mb=self._process.memory_info().rss / 1e6))
        if self.runner.busy:
            self.elapsed.setText(tr("Elapsed {took:.1f} s", took=time.perf_counter() - self.runner.started_at))

    @Slot()
    def _refresh_actions(self, *_) -> None:
        busy, ok = self.runner.busy, self.panel.valid
        for a in (self.act_run, self.act_verify, self.act_compare, self.act_matlab, self.act_golden, self.compare_view.start,
                  self.compare_view.matlab):
            a.setEnabled(ok and not busy)
        self.act_save.setEnabled(ok)
        self.act_save_as.setEnabled(ok)
        self.act_cancel.setEnabled(busy and not self.runner.cancelling)
        self.act_export.setEnabled(self.state.results is not None and not busy)

    @Slot(object)
    def _config_changed(self, cfg: SimConfig) -> None:
        self.setWindowModified(cfg != self._saved)
        self.setWindowTitle(f"{self.path.name if self.path else cfg.name}[*] - {tr('FLS simulator')}")

    @Slot(object)
    def _warmed(self, seconds: float) -> None:
        self.log(tr("Kernels ready after {seconds:.1f} s.", seconds=seconds))

    @Slot(str)
    def _target_clicked(self, target_id: str) -> None:
        self.panel.sections["targets"].expand()
        self.panel.targets.select_id(target_id)

    # ------------------------------------------------------------------ tasks

    def run(self) -> None:
        self.panel.commit()
        if self.panel.valid:
            self.runner.start(RUN, partial(tasks.run, self.state.cfg))

    def verify(self) -> None:
        self.panel.commit()
        if not self.panel.valid:
            return
        self.runner.start(VERIFY, partial(tasks.closed_loop, self.state.cfg, self._usable_ping()))

    def _usable_ping(self):
        """The last ping, if only imaging settings changed since.

        A cancelled comparison leaves a newer ping than the last results, which its finished images belong to.
        """
        def signal(cfg: SimConfig) -> dict:
            return cfg.model_dump(exclude={"imaging", "output", "name"})

        wanted = signal(self.state.cfg)
        return next((r.ping for r in (self.state.results, self.compare_view.source) if r and signal(r.cfg) == wanted), None)

    def cancel(self) -> None:
        """Ask the running task to stop. It ends at its next check, usually within a fraction of a second."""
        if self.runner.busy and not self.runner.cancelling:
            self.runner.cancel()
            self.stage.setText(tr("{name}: cancelling...", name=tr(self.runner.name)))
            self._refresh_actions()

    def compare(self) -> None:
        self.panel.commit()
        if not self.panel.valid or self.runner.busy:
            return
        self.tabs.setCurrentWidget(self.compare_view)
        view, cfg, ping = self.compare_view, self.state.cfg, self._usable_ping()
        if not view.checked():
            self.log(tr("Tick at least one algorithm in the Compare tab."))
            return
        methods = view.wanted(cfg, ping)
        if not methods:
            self.log(tr("Every ticked algorithm already has an image for these settings."))
            return
        self.runner.start(COMPARE, partial(tasks.compare, cfg, ping, methods, self._compared.emit))

    @Slot(object)
    def _image_ready(self, item: tasks.Compared) -> None:
        if self.runner.busy and not self.runner.cancelling:       # not an image that was on its way during a cancel
            self.compare_view.imageReady.emit(item)

    def export_matlab(self) -> None:
        self.panel.commit()
        if not self.panel.valid or self.runner.busy:
            return
        folder = QtWidgets.QFileDialog.getExistingDirectory(self, tr("Folder for the MATLAB files"),
                                                            str(self.settings.value("matlab_folder", "")))
        if folder:
            self.settings.setValue("matlab_folder", folder)
            self.start_matlab(Path(folder))

    def start_matlab(self, folder: Path) -> None:
        cfg = self.state.cfg
        methods = self.compare_view.checked() or [cfg.imaging.beamformer.method]
        self.runner.start(MATLAB, partial(tasks.matlab, cfg, self._usable_ping(), methods, folder))

    def golden(self) -> None:
        self.panel.commit()
        if self.panel.valid:
            self.runner.start(GOLDEN, partial(tasks.golden, self.state.cfg))

    def export(self) -> None:
        if self.state.results is None:
            return
        dialog = ExportDialog(self.state.results, self.settings, self)
        if dialog.exec() == QtWidgets.QDialog.DialogCode.Accepted:
            self.start_export(dialog.options())

    def start_export(self, options) -> None:
        r = self.state.results

        def work(progress, cancel):
            return export(r.ping, r.cfg, options, folder=options.folder, cancel=cancel)

        self.runner.start(EXPORT, work)

    @Slot(str)
    def _task_started(self, name: str) -> None:
        self.log(tr("{name} started.", name=tr(name)))
        self.stage.setText(tr("{name}: starting", name=tr(name)))
        # Export reports no steps, so its bar only shows that work is going on.
        self.progress.setRange(0, 0 if name == EXPORT else 1000)
        self.progress.setValue(0)
        self._refresh_actions()

    @Slot(object)
    def _task_progress(self, e) -> None:
        if self.runner.busy and not self.runner.cancelling:
            self.progress.setValue(int(1000 * e.fraction))
            self.stage.setText(f"{tr(self.runner.name)}: {tr_message(e.message)} ({100 * e.fraction:.0f}%)")

    @Slot(str, str, object, str)
    def _task_finished(self, name: str, outcome: str, result: object, trace: str) -> None:
        took = time.perf_counter() - self.runner.started_at
        self.elapsed.setText(tr("Elapsed {took:.1f} s", took=took))
        self.progress.setRange(0, 1000)
        self.progress.setValue(1000 if outcome == "done" else 0)
        shown = tr(name)
        self.stage.setText({"done": tr("{name} finished", name=shown), "cancelled": tr("{name} cancelled", name=shown),
                            "failed": tr("{name} failed", name=shown)}[outcome])
        if outcome == "cancelled":
            self.log(tr("{name} cancelled after {took:.1f} s. Earlier results are unchanged.", name=shown, took=took))
            if name == COMPARE and self.state.results is None and self.compare_view.source is not None:
                self.state.set_results(self.compare_view.source)       # finished images came with the first ping
        elif outcome == "failed":
            message = tr_message(str(result))
            self.log(tr("{name} failed: {message}", name=shown, message=message))
            self.log(trace.rstrip())
            self._show_failure(shown, message)
        else:
            self.log(tr("{name} finished in {took:.1f} s.", name=shown, took=took))
            {RUN: self._show_results, VERIFY: self._show_results, GOLDEN: self._show_report,
             EXPORT: self._show_export, COMPARE: self._show_comparison, MATLAB: self._show_matlab}[name](result)
        self._refresh_actions()

    def _show_failure(self, name: str, message: str) -> None:
        box = QtWidgets.QMessageBox(QtWidgets.QMessageBox.Icon.Warning, tr("{name} failed", name=name), message,
                                    parent=self)
        box.setInformativeText(tr("The log holds the details. Earlier results are unchanged."))
        box.open()

    def _show_results(self, r: Results) -> None:
        s = r.ping.stats
        if self.state.results is None or r.ping is not self.state.results.ping:
            self.log("  " + tr("{channels} channels x {samples:,} samples, {scatterers:,} seafloor scatterers, "
                               "peak memory {mb:,.0f} MB", channels=r.ping.num_elements, samples=r.ping.num_samples,
                               scatterers=r.ping.truth.seafloor_scatterers, mb=s.peak_memory_mb))
            for line in s.log:
                self.log("  " + tr_message(line))
        for m in r.measurements:
            t = m.target
            self.log("  " + tr("{id}: range error {range:+.1f} mm, bearing error {bearing:+.3f} deg, "
                               "SNR {snr:.1f} dB against {theory:.1f} dB in noise-only theory", id=t.id,
                               range=1e3 * t.range_error_m, bearing=t.bearing_error_deg, snr=m.snr_db,
                               theory=m.snr_theory_db))
        self.state.set_results(r)
        self.tabs.setCurrentWidget(self.imaging if r.image is not None else self.waveforms)
        if r.image is not None:
            self.imaging.tabs.setCurrentIndex(0)

    def _show_comparison(self, r: Results) -> None:
        if self.state.results is None or self.state.results.ping is not r.ping:
            self.state.set_results(r)
        names = ", ".join(tr(ALGORITHMS[k].name, "choice") for k in self.compare_view.shown())
        self.log("  " + tr("Images: {names}", names=names))

    def _show_matlab(self, result) -> None:
        r, files = result
        if self.state.results is None or self.state.results.ping is not r.ping:
            self.state.set_results(r)
        self.log("  " + tr("{count} files in {folder}. Open {name} in MATLAB and press Run.", count=len(files),
                           folder=files[0].parent, name=files[0].name))

    def _show_report(self, report) -> None:
        for c in report.checks:
            result, name, measured, limit, note = check_cells(c)
            self.log(f"  {result}  {name}: {measured} ({limit})" + (f"  [{note}]" if note else ""))
        self.log("  " + tr("{good} of {total} checks passed", good=sum(c.passed for c in report.checks),
                           total=len(report.checks)))
        self.state.set_report(report)
        self.tabs.setCurrentWidget(self.imaging)

    def _show_export(self, files: list[Path]) -> None:
        self.log("  " + tr("{count} files in {folder}: {names}", count=len(files), folder=files[0].parent,
                           names=", ".join(f.name for f in files)))

    # ------------------------------------------------------------------ files

    def _may_discard(self) -> bool:
        """Ask before edits are lost."""
        if self.panel.valid and self.state.cfg == self._saved:
            return True
        b = QtWidgets.QMessageBox.StandardButton
        got = QtWidgets.QMessageBox.question(self, tr("Unsaved changes"),
                                             tr("Save the changes to this configuration first?"),
                                             b.Save | b.Discard | b.Cancel, b.Save)
        if got == b.Save:
            return self.save_config()
        return got == b.Discard

    def _adopt(self, cfg: SimConfig, path: Path | None) -> None:
        self.path, self._saved = path, cfg
        self.panel.load(cfg)
        self._config_changed(cfg)

    def load_preset(self, name: str) -> None:
        if self._may_discard():
            self._adopt(PRESETS[name](), None)
            self.log(tr("Loaded the built-in scenario {name}.", name=name))

    def open_config(self) -> None:
        if not self._may_discard():
            return
        start = str(self.settings.value("config_folder", ""))
        name, _ = QtWidgets.QFileDialog.getOpenFileName(self, tr("Open configuration"), start, _config_filter())
        if name:
            self.open_path(Path(name))

    def open_path(self, path: Path) -> bool:
        try:
            cfg = load_config(path)
        except ConfigError as exc:
            message = tr_message(str(exc))
            self.log(tr("Could not open {name}: {message}", name=path.name, message=message))
            QtWidgets.QMessageBox(QtWidgets.QMessageBox.Icon.Warning, tr("Could not open the configuration"), message,
                                  parent=self).open()
            return False
        self.settings.setValue("config_folder", str(path.parent))
        self._adopt(cfg, path)
        self.log(tr("Opened {path}.", path=path))
        return True

    def save_config(self) -> bool:
        return self.save_config_as() if self.path is None else self._write(self.path)

    def save_config_as(self) -> bool:
        start = Path(str(self.settings.value("config_folder", ""))) / f"{self.state.cfg.name}.yaml"
        name, _ = QtWidgets.QFileDialog.getSaveFileName(self, tr("Save configuration"), str(start), _config_filter())
        if not name:
            return False
        path = Path(name)
        return self._write(path if path.suffix else path.with_suffix(".yaml"))

    def _write(self, path: Path) -> bool:
        self.panel.commit()
        if not self.panel.valid:
            return False
        try:
            save_config(self.state.cfg, path)
        except OSError as exc:
            self.log(tr("Could not save {path}: {message}", path=path, message=exc))
            QtWidgets.QMessageBox(QtWidgets.QMessageBox.Icon.Warning, tr("Could not save"), str(exc), parent=self).open()
            return False
        self.path, self._saved = path, self.state.cfg
        self.settings.setValue("config_folder", str(path.parent))
        self._config_changed(self.state.cfg)
        self.log(tr("Saved {path}.", path=path))
        return True

    def closeEvent(self, e: QtGui.QCloseEvent) -> None:
        if self._closed:
            e.accept()
            return
        if not self._may_discard():
            e.ignore()
            return
        self._closed = True
        self.settings.setValue("layout/geometry", self.saveGeometry())
        self.settings.setValue("layout/sides", self.sides.saveState())
        self.settings.setValue("layout/stack", self.stack.saveState())
        self.settings.sync()
        self.hide()
        self._stop_background()
        e.accept()
        self.closed.emit()

    def _stop_background(self) -> bool:
        """Cancel everything and wait for it, but never longer than ``CLOSE_LIMIT_S`` in total.

        Only a compilation of the kernels on the first start can take longer. It holds nothing that has to be saved, so
        the process may end without it. Returns False in that case.
        """
        end = time.monotonic() + CLOSE_LIMIT_S
        self.clock.stop()
        self.scene.timer.stop()
        self._stop_warming.cancel()
        self.runner.cancel()
        jobs = (self.scene.job, self.scene3d.job, self.waveforms.job, self.imaging.job, self.warmer)
        for job in jobs:
            job.close()
        return all([q.shutdown(max(0, int(1000 * (end - time.monotonic())))) for q in (self.runner, *jobs)])
