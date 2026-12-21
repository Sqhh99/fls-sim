"""Interface tests on an offscreen display."""

import ast
import os
import time
from pathlib import Path

import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")
pytest.importorskip("pyqtgraph")

from pydantic import BaseModel  # noqa: E402
from PySide6 import QtCore, QtWidgets  # noqa: E402

import fls_sim  # noqa: E402
from conftest import merged  # noqa: E402
from fls_sim.core.api import golden_scene, load_config, load_ping, prepare, scene_preview  # noqa: E402
from fls_sim.core.config import SimConfig  # noqa: E402
from fls_sim.core.config.presets import baseline, golden_reference, shadow_demo  # noqa: E402
from fls_sim.gui import theme  # noqa: E402
from fls_sim.gui.main_window import MainWindow  # noqa: E402
from fls_sim.gui.panels.editors import NumberEdit  # noqa: E402
from fls_sim.gui.views.imaging import merge_rows  # noqa: E402


@pytest.fixture(scope="session")
def app():
    a = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    theme.apply(a)
    return a


def wait(app, done, limit=120.0):
    end = time.time() + limit
    while not done():
        assert time.time() < end, "timed out"
        app.processEvents(QtCore.QEventLoop.ProcessEventsFlag.AllEvents, 10)
        time.sleep(0.001)
    for _ in range(5):
        app.processEvents()


@pytest.fixture
def window(app, small, tmp_path):
    w = MainWindow(small, settings=QtCore.QSettings(str(tmp_path / "s.ini"), QtCore.QSettings.Format.IniFormat), warm=False)
    w.show()
    wait(app, lambda: w.scene.preview is not None)
    yield w
    w._saved = w.state.cfg
    w.panel.valid = True
    w.close()
    app.processEvents()


def edit(form, path, value):
    """Change an editor the way a user does, through its own widget."""
    w = form.editors[path]
    if hasattr(w, "cells"):
        for c, v in zip(w.cells, value):
            c.setValue(v)
    elif isinstance(w, QtWidgets.QComboBox):
        w.setCurrentIndex(w.findData(value))
    elif isinstance(w, QtWidgets.QCheckBox):
        w.setChecked(value)
    elif isinstance(w, QtWidgets.QLineEdit):
        w.setText(value)
        w.editingFinished.emit()
    elif hasattr(w, "inner"):
        w.box.setChecked(value is not None)
        if value is not None:
            w.inner.setValue(value)
    else:
        w.setValue(value)


def form_with(window, path):
    return next(f for f in window.panel.forms if path in f.editors)


def test_gui_uses_only_the_public_engine_interface():
    allowed = ("core.api", "core.config", "core.config.models", "core.config.presets")
    for path in (Path(fls_sim.__file__).parent / "gui").rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.ImportFrom) and (node.module or "").startswith("core"):
                assert node.module in allowed, f"{path.name}: {node.module}"
            if isinstance(node, ast.Import | ast.ImportFrom):
                names = [a.name for a in node.names] + [getattr(node, "module", None) or ""]
                assert not any("matplotlib" in n for n in names)


def test_every_setting_can_be_edited(window):
    have = {p for f in window.panel.forms for p in f.editors}

    def leaves(model, path=()):
        for name, info in model.model_fields.items():
            a = info.annotation
            if isinstance(a, type) and issubclass(a, BaseModel):
                yield from leaves(a, (*path, name))
            else:
                yield (*path, name)

    missing = {p for p in leaves(SimConfig) if p[0] not in ("schema_version", "targets", "output")} - have
    assert not missing
    from fls_sim.core.config.models import TargetConfig
    assert {p[1] for p in window.panel.targets.form.editors} == set(TargetConfig.model_fields)


@pytest.mark.parametrize("cfg", [baseline(), golden_reference(), shadow_demo()], ids=lambda c: c.name)
def test_loading_a_configuration_changes_nothing(window, cfg):
    window.panel.load(cfg)
    assert window.state.cfg == cfg and window.panel.valid


@pytest.mark.parametrize("path,value", [
    (("waveform", "center_frequency_hz"), 95e3), (("array", "kind"), "ula"), (("array", "spacing_m"), 0.006),
    (("array", "spacing_m"), None), (("platform", "velocity_ned_mps"), (1.5, 0.0, 0.0)),
    (("receiver", "adc", "bits"), 24), (("reverberation", "enabled"), False), (("receiver", "tvg", "offset_db"), -10.0),
    (("environment", "sound_speed_mps"), None), (("noise_field", "coherence"), "isotropic")])
def test_an_edit_reaches_the_configuration(window, path, value):
    edit(form_with(window, path), path, value)
    node = window.state.cfg
    for key in path:
        node = getattr(node, key)
    assert node == value


def test_seed_and_channel_lists(window):
    edit(form_with(window, ("seed",)), ("seed",), "9007199254740993")
    edit(form_with(window, ("impairments", "dead_channels")), ("impairments", "dead_channels"), "1, 4-6")
    assert window.state.cfg.seed == 9007199254740993
    assert window.state.cfg.impairments.dead_channels == [1, 4, 5, 6]


def test_invalid_values_block_running_and_explain_why(window):
    good = window.state.cfg
    path = ("receiver", "iq_sample_rate_hz")
    edit(form_with(window, path), path, 47000.0)
    assert not window.panel.valid and not window.act_run.isEnabled() and not window.act_verify.isEnabled()
    assert "must divide" in window.panel.problem.text() and window.state.cfg == good
    edit(form_with(window, path), path, 50000.0)
    assert window.panel.valid and window.act_run.isEnabled() and window.panel.problem.isHidden()
    edit(form_with(window, ("impairments", "dead_channels")), ("impairments", "dead_channels"), "x")
    assert "Dead channels" in window.panel.problem.text()


def test_number_editor_accepts_scientific_notation(app):
    w = NumberEdit(0, 1e7, "Hz")
    w.lineEdit().setText("125e3 Hz")
    w.interpretText()
    assert w.get() == 125000 and w.text() == "125000 Hz"
    w.set_value(1e-4)
    assert w.text() == "0.0001 Hz"


def test_fields_appear_only_when_they_matter(window):
    f = form_with(window, ("array", "kind"))
    row = f._rows[("array", "table_csv")][1]
    assert not f._form.isRowVisible(row)
    edit(f, ("array", "kind"), "table")
    assert f._form.isRowVisible(row) and not window.panel.valid      # a table needs its file


def test_target_manager(window, app):
    p = window.panel.targets
    p.add_button.click()
    assert [t.id for t in window.state.cfg.targets] == ["T1", "T2"]
    edit(p.form, ("target", "shape"), "box")
    edit(p.form, ("target", "dimensions_m"), (1.0, 3.0, 2.0))
    edit(p.form, ("target", "position_ned_m"), (14.0, 0.0, 19.0))
    edit(p.form, ("target", "echo_model"), "highlights")
    t = window.state.cfg.targets[1]
    assert (t.shape, t.dimensions_m, t.position_ned_m, t.echo_model) == ("box", (1, 3, 2), (14, 0, 19), "highlights")
    wait(app, lambda: len(window.scene.preview.targets) == 2)
    assert len(window.scene.preview.targets[1].shadow_ne) > 2
    edit(p.form, ("target", "shape"), "point")                        # highlights need a surface
    assert window.panel.valid and window.state.cfg.targets[1].echo_model == "point"
    p.copy_button.click()
    assert [t.id for t in window.state.cfg.targets] == ["T1", "T2", "T3"]
    edit(p.form, ("target", "id"), "T1")
    assert "unique" in window.panel.problem.text()
    p.delete_button.click()
    p.delete_button.click()
    p.delete_button.click()
    assert window.state.cfg.targets == [] and not p.delete_button.isEnabled()


def test_preview_agrees_with_the_simulation():
    for cfg in (baseline(), shadow_demo()):
        s, p = prepare(cfg), scene_preview(cfg)
        assert p.seafloor_scatterers == s.seafloor.num_scatterers and p.raw_size_mb == pytest.approx(
            s.num_samples * 128 * 4 / 1e6, rel=1e-3)


def test_save_and_open(window, tmp_path, monkeypatch):
    path = ("waveform", "taper")
    edit(form_with(window, path), path, 0.25)
    assert window.isWindowModified()
    target = tmp_path / "scene.yaml"
    monkeypatch.setattr(QtWidgets.QFileDialog, "getSaveFileName", lambda *a, **k: (str(target), ""))
    assert window.save_config() and not window.isWindowModified()
    assert load_config(target) == window.state.cfg
    window._adopt(golden_reference(), None)
    monkeypatch.setattr(QtWidgets.QFileDialog, "getOpenFileName", lambda *a, **k: (str(target), ""))
    window.open_config()
    assert window.state.cfg.waveform.taper == 0.25 and window.path == target
    bad = tmp_path / "bad.yaml"
    bad.write_text("waveform: {nope: 1}")
    before = window.state.cfg
    assert not window.open_path(bad) and window.state.cfg == before


def test_run_verify_export(window, app, tmp_path):
    window.act_run.trigger()
    assert window.runner.busy and window.act_cancel.isEnabled() and not window.act_run.isEnabled()
    wait(app, lambda: not window.runner.busy)
    wf = window.waveforms
    assert window.tabs.currentWidget() is wf and window.act_export.isEnabled()
    for mode in ("Waveform", "Spectrum", "Spectrogram"):
        for grid, n in ((0, 1), (1, 4), (2, 16)):
            wf.mode.setCurrentText(mode)
            wf.grid.setCurrentIndex(grid)
            wait(app, lambda m=mode, k=n: wf._layout is not None and wf._layout[0] == m and len(wf.plots) == k)
    wf.mode.setCurrentText("Waveform")
    wf.grid.setCurrentIndex(1)
    wait(app, lambda: len(wf.plots) == 4 and wf._layout[0] == "Waveform")
    wf.next.click()
    wait(app, lambda: "Channel 4" in wf.plots[0].titleLabel.text)
    x, y = wf.items[0].getOriginalDataset()
    assert np.array_equal(y, window.state.results.ping.volts(4))

    ping = window.state.results.ping
    window.act_verify.trigger()
    wait(app, lambda: not window.runner.busy and window.imaging.display is not None)
    im = window.imaging
    assert window.state.results.ping is ping                       # the same raw data, not a new run
    assert im.table.rowCount() == 1 and im.table.item(0, 0).text() == "T1"
    assert abs(float(im.table.item(0, 1).text())) < 10
    for view in ("Range-bearing", "Sector"):
        im.view.setCurrentText(view)
        for scale in ("Received level", "Apparent target strength"):
            im.scale.setCurrentText(scale)
            im.span.setValue(30)
            assert im.image.getLevels() == pytest.approx([im.top.value() - 30, im.top.value()])
    # A 0 dB target shows its own target strength on the calibrated scale.
    k = np.nanmax(im.display.grid + im._offset(im.display.grid_range))
    assert k == pytest.approx(0.0, abs=2.0)
    im.cmap.setCurrentText("Amber")

    assert not window.state.stale
    edit(form_with(window, ("waveform", "taper")), ("waveform", "taper"), 0.1)
    assert window.state.stale and window.stale.isVisibleTo(window)

    opts = window.state.results.cfg.output.model_copy(update=dict(formats=["bin"], dtype="int32", endian="big",
                                                                  folder=str(tmp_path / "out")))
    window.start_export(opts)
    wait(app, lambda: not window.runner.busy)
    back, cfg = load_ping(tmp_path / "out")
    assert np.array_equal(back.adc, ping.adc) and cfg == window.state.results.cfg


@pytest.mark.timing
def test_cancel_keeps_earlier_results(window, app):
    window.run()
    wait(app, lambda: not window.runner.busy)
    first = window.state.results
    p = ("reverberation", "scatterers_per_cell")
    edit(form_with(window, p), p, 400)
    window.run()
    wait(app, lambda: window.progress.value() > 30)
    t = time.perf_counter()
    window.act_cancel.trigger()
    wait(app, lambda: not window.runner.busy)
    assert time.perf_counter() - t < 2.5
    assert window.state.results is first and "cancelled" in window.stage.text()


def test_failures_are_reported(window, app):
    p = ("impairments", "dead_channels")
    edit(form_with(window, p), p, "500")
    window.run()
    wait(app, lambda: not window.runner.busy)
    assert "failed" in window.stage.text() and "outside 0..15" in window.log_box.toPlainText()
    for b in window.findChildren(QtWidgets.QMessageBox):
        b.close()


@pytest.mark.timing
def test_interface_stays_responsive_during_a_run(window, app):
    p = ("reverberation", "scatterers_per_cell")
    edit(form_with(window, p), p, 600)          # long enough for a fast machine too
    beats = [time.perf_counter()]
    timer = QtCore.QTimer(interval=5)
    timer.timeout.connect(lambda: beats.append(time.perf_counter()))
    timer.start()
    window.run()
    wait(app, lambda: not window.runner.busy)
    timer.stop()
    gaps = np.diff(beats)
    assert len(beats) > 50 and np.percentile(gaps, 99) < 0.1 and gaps.max() < 0.6


def test_export_dialog(window, app, tmp_path):
    from fls_sim.gui.dialogs import ExportDialog

    window.run()
    wait(app, lambda: not window.runner.busy)
    d = ExportDialog(window.state.results, window.settings, window)
    d.folder.setText(str(tmp_path))
    n = window.state.results.ping
    assert d.size_mb() == pytest.approx((n.adc.size * 4 + n.iq.size * 8) / 1e6)
    d.mat.setChecked(False)
    assert not d.go.isEnabled()
    d.bin.setChecked(True)
    d.dtype.setCurrentIndex(1)
    d.endian.setCurrentIndex(1)
    o = d.options()
    assert d.go.isEnabled() and (o.formats, o.dtype, o.endian) == (["bin"], "int32", "big")


def test_golden_report_is_shown(window):
    from fls_sim.core.verify.report import Check, VerificationReport

    window._show_report(VerificationReport([Check("golden", "Output SNR", 32.0, 32.1, 0.5, "dB"),
                                            Check("physics", "Shadow depth", 12.0, 0, 20, "dB", "at_least")]))
    t = window.imaging.checks
    assert [t.item(i, 0).text() for i in range(2)] == ["Pass", "Fail"] and "1 of 2" in window.imaging.checks_note.text()


def test_golden_scene_hits_its_snr(small):
    from fls_sim.core.engine import ground_truth

    g = golden_scene(merged(small, array={"num_elements": 48}, waveform={"kind": "hfm"}))
    assert ground_truth(prepare(g)).targets[0].output_snr_db == pytest.approx(32.0, abs=1e-6)
    assert g.array.num_elements == 48 and g.waveform.kind == "hfm" and not g.reverberation.enabled


def test_merging_rows_keeps_peaks():
    a = np.zeros((10, 3))
    a[7, 1] = 5
    assert merge_rows(a, 4).shape == (3, 3) and merge_rows(a, 4)[1, 1] == 5


def test_program_starts_and_ends_cleanly():
    """The whole program in its own process, including the way it exits."""
    import subprocess
    import sys

    out = subprocess.run([sys.executable, "-m", "fls_sim.gui", "golden_reference", "--lang", "zh", "--smoke-test"],
                         capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
    assert out.returncode == 0, out.stderr
    assert "Traceback" not in out.stderr
