"""Interface tests on an offscreen display."""

import ast
import os
import threading
import time
from pathlib import Path

import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")
pytest.importorskip("pyqtgraph")

from pydantic import BaseModel  # noqa: E402
from PySide6 import QtCore, QtGui, QtWidgets  # noqa: E402

import fls_sim  # noqa: E402
from conftest import merged  # noqa: E402
from fls_sim.core.api import golden_scene, load_config, load_ping, prepare, scene_preview  # noqa: E402
from fls_sim.core.config import SimConfig  # noqa: E402
from fls_sim.core.config.presets import baseline, golden_reference, shadow_demo  # noqa: E402
from fls_sim.gui import main_window, theme, workers  # noqa: E402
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


# --------------------------------------------------------------------------- comparison and 3D scene

def test_compare_images_the_ticked_algorithms(window, app):
    view = window.compare_view
    view.set_checked(["das", "cf", "slsc"])
    window.compare()
    assert window.tabs.currentWidget() is view
    wait(app, lambda: not window.runner.busy and len(view._plots) == 3)
    assert view.shown() == ["das", "cf", "slsc"] and view.table.rowCount() == 3
    assert view.target.currentText() == "T1" and view.table.columnCount() == 10
    ping = window.state.results.ping
    assert not window.stale.isVisible() and window.state.results.image is None

    # A parameter edited here reaches the configuration, and only its algorithm is imaged again.
    view.select("cf")
    path = ("imaging", "beamformer", "cf_exponent")
    assert not view.form.editors[path].isHidden() and view.form.editors[("imaging", "beamformer", "rl_iterations")].isHidden()
    edit(view.form, path, 2.0)
    assert window.state.cfg.imaging.beamformer.cf_exponent == 2.0
    assert view.wanted(window.state.cfg, ping) == ["cf"] and view.nodes["cf"].text(1) == "changed"
    before = {k: q.image for k, q in view.items.items()}
    window.compare()
    wait(app, lambda: not window.runner.busy and view.items["cf"].image is not before["cf"])
    assert view.items["das"].image is before["das"] and view.items["das"].ping is ping
    assert not window.runner.busy and not view.wanted(window.state.cfg, ping)
    window.compare()                                         # nothing to do
    assert not window.runner.busy

    # The edited value is also shown in the panel on the left, and the other way round.
    edit(form_with(window, path), path, 1.5)
    assert view.form.editors[path].value() == 1.5

    # Unticking hides an image without forgetting it; another ping replaces all.
    view.set_checked(["cf"])
    wait(app, lambda: list(view._plots) == ["cf"])
    view.set_checked(["das"])
    edit(form_with(window, ("seed",)), ("seed",), "77")
    window.compare()
    wait(app, lambda: not window.runner.busy and set(view.items) == {"das"} and view.items["das"].ping is not ping)


def test_compare_shows_cuts_numbers_and_colors(window, app):
    view = window.compare_view
    view.set_checked(["das", "shaded", "music"])
    window.compare()
    wait(app, lambda: not window.runner.busy and len(view._plots) == 3)
    colors = dict(view.colors)
    assert len(set(colors.values())) == 3
    view.set_checked(["shaded", "music"])
    wait(app, lambda: len(view._plots) == 2)
    assert {k: view.colors[k] for k in ("shaded", "music")} == {k: colors[k] for k in ("shaded", "music")}
    for key in ("shaded", "music"):
        (u, a), (r, b) = view._cuts(key)
        m = view._metrics(key)
        assert u.size == a.size == 32 and r.size == b.size and a[m.column] == b[m.row] == pytest.approx(0, abs=1e-4)
    level = {view.table.item(i, 0).text(): view.table.item(i, 2).text() for i in range(view.table.rowCount())}
    assert level["MUSIC"] == "\u2013" and abs(float(level["Shaded CBF"].replace("\u2212", "-"))) < 3
    for i in range(view.reference.count()):
        view.reference.setCurrentIndex(i)
    for i in range(3):
        view.tabs.setCurrentIndex(i)
        app.processEvents()
    w = view.bearing_cut
    view.tabs.setCurrentIndex(1)
    app.processEvents()
    view._cut_hover(w, w.plotItem.vb.sceneBoundingRect().center())
    assert view._cross[w][1].isVisible() and "MUSIC" in view._cross[w][1].textItem.toPlainText()


def test_imaging_tab_uses_the_chosen_algorithm(window, app):
    path = ("imaging", "beamformer", "method")
    edit(form_with(window, path), path, "slsc")
    assert not form_with(window, path).editors[("imaging", "beamformer", "slsc_max_lag")].isHidden()
    window.verify()
    wait(app, lambda: not window.runner.busy and window.imaging.display is not None)
    assert window.state.results.image.method == "slsc" and not window.imaging.scale.isEnabled()
    assert "Coherence" in window.imaging.bar.getAxis("left").labelText and window.imaging.top.value() <= 1
    assert "delay-and-sum" in window.imaging.note.text()


def test_matlab_export_from_the_window(window, app, tmp_path):
    window.compare_view.set_checked(["das", "mvdr"])
    window.start_matlab(tmp_path / "code")
    wait(app, lambda: not window.runner.busy)
    assert "methods = {'das', 'mvdr'};" in (tmp_path / "code" / "run_beamforming.m").read_text()
    assert (tmp_path / "code" / "ping.mat").exists() and window.state.results is not None


def test_projection_agrees_with_the_camera():
    from fls_sim.gui.views.scene3d import Camera, Projector, clip_near

    camera = Camera(np.array([10.0, 5.0, 20.0]), 40.0, azimuth=30.0, elevation=25.0)
    right, up, ahead = camera.basis()
    np.testing.assert_allclose(np.array([right, up, ahead]) @ np.array([right, up, ahead]).T, np.eye(3), atol=1e-12)
    np.testing.assert_allclose(np.cross(right, up), -ahead, atol=1e-12)          # not mirrored: right, up and toward the viewer
    view = Projector(camera, 800, 600)
    np.testing.assert_allclose(view.screen(view.view(camera.center))[0], [400, 300], atol=1e-9)
    assert view.screen(view.view(camera.center + [0, 0, -2]))[0, 1] < 300        # shallower is higher on the screen
    # The seafloor under a pixel projects back to that pixel.
    north, east, far = view.floor_points(20.0, 50)
    i, j = np.nonzero(np.isfinite(far))
    pts = np.column_stack([north[i, j], east[i, j], np.full(i.size, 20.0)])
    np.testing.assert_allclose(view.screen(view.view(pts)), np.column_stack([25 + 50 * j, 25 + 50 * i]), atol=1e-6)
    cut = clip_near(np.array([[0, 0, -1.0], [1, 0, 3.0], [-1, 0, 3.0]]), 1.0)
    assert len(cut) == 4 and cut[:, 2].min() == pytest.approx(1.0)
    assert len(clip_near(np.array([[0, 0, -1.0], [1, 0, -3.0]]), 1.0, closed=False)) == 0


def pixels(canvas):
    image = canvas.grab().toImage().convertToFormat(QtGui.QImage.Format.Format_RGB32)
    return np.frombuffer(image.constBits(), np.uint8).reshape(image.height(), image.width(), 4)[..., 2::-1].astype(int)


def test_3d_scene_draws_targets_and_the_sonar_image(window, app):
    window.tabs.setCurrentWidget(window.scene3d)
    view, canvas = window.scene3d, window.scene3d.canvas
    wait(app, lambda: canvas.preview is not None)
    canvas.look("From above")
    plain = pixels(canvas)
    (name, at), = canvas._marks
    x, y = int(at.x()), int(at.y())
    assert name == "T1" and plain[y, x, 0] > 150 > 100 > plain[y, x, 2]            # the orange target
    # From above, north is up and east is to the right.
    assert at.x() > canvas.width() / 2

    clicked = []
    view.targetClicked.connect(clicked.append)
    for kind in (QtCore.QEvent.Type.MouseButtonPress, QtCore.QEvent.Type.MouseButtonRelease):
        button = QtCore.Qt.MouseButton.LeftButton
        app.sendEvent(canvas, QtGui.QMouseEvent(kind, at, canvas.mapToGlobal(at), button, button, QtCore.Qt.KeyboardModifier.NoModifier))
    assert clicked == ["T1"]

    window.verify()
    wait(app, lambda: not window.runner.busy and canvas.drape is not None)
    assert view.source.currentData() == "das"
    assert (np.abs(pixels(canvas) - plain).sum(-1) > 60).mean() > 0.1               # the image covers part of the seafloor
    view.source.setCurrentIndex(0)
    assert canvas.drape is None
    for name in ("Overview", "From above", "From the side", "From the sonar"):
        canvas.look(name)
        canvas.grab()
    camera = canvas.camera
    canvas.orbit(10, -500)
    assert camera.elevation == 2.0 and camera.eye[2] < canvas.preview.water_depth_m   # stays above the seafloor
    canvas.zoom(1e-9)
    canvas.pan(30, 40)
    canvas.grab()
    view.stretch.setValue(40)
    assert canvas.stretch == 4.0
    canvas.grab()


def test_3d_scene_handles_every_preset(window, app):
    for cfg in (baseline(), shadow_demo(), merged(shadow_demo(), platform={"position_ned_m": (0.0, 0.0, 19.9), "pitch_deg": -60.0},
                                                   transmitter={"vertical_beamwidth_deg": None, "horizontal_sector_deg": None})):
        window.scene3d.set_preview(scene_preview(cfg))
        for name in ("Overview", "From above", "From the side", "From the sonar"):
            window.scene3d.canvas.look(name)
            assert pixels(window.scene3d.canvas).std() > 3


def test_cancelling_a_comparison_keeps_finished_images(window, app):
    view = window.compare_view
    view.set_checked(["das"])
    window.compare()
    wait(app, lambda: not window.runner.busy and list(view._plots) == ["das"])
    done, ping = view.items["das"], window.state.results.ping
    view.set_checked(["das", "cf", "sbl", "iaa"])
    window.compare()
    window.act_cancel.trigger()
    wait(app, lambda: not window.runner.busy)
    assert view.items["das"] is done and window.state.results.ping is ping
    assert len(view.items) < 4
    window.compare()                                          # the rest can be finished later
    wait(app, lambda: not window.runner.busy and len(view._plots) == 4)
    assert view.items["das"] is done


def test_library_targets_and_model_import(window, app, tmp_path, monkeypatch):
    from fls_sim.core.api import LIBRARY

    p = window.panel.targets
    entries = {a.data(): a for a in p.library_button.menu().actions() if a.data()}
    assert set(entries) == {"point", "sphere", "box", "cylinder", *LIBRARY}
    entries["ship"].trigger()
    t = window.state.cfg.targets[-1]
    assert (t.shape, t.name, t.dimensions_m, t.target_strength_db) == ("ship", "Ship", LIBRARY["ship"].dimensions_m, 10.0)

    good, bad = tmp_path / "part.obj", tmp_path / "bad.stl"
    good.write_text("v 0 0 0\nv 4000 0 0\nv 0 2000 0\nv 0 0 1000\nf 1 3 2\nf 1 2 4\nf 1 4 3\nf 2 3 4\n")      # millimeters
    bad.write_bytes(b"nonsense")
    chosen = [str(bad)]
    monkeypatch.setattr(QtWidgets.QFileDialog, "getOpenFileName", lambda *a, **k: (chosen[0], ""))
    p.import_action.trigger()
    (box,) = p.findChildren(QtWidgets.QMessageBox)
    assert "not an STL file" in box.text() and len(window.state.cfg.targets) == 2
    box.close()
    chosen[0] = str(good)
    p.import_action.trigger()
    t = window.state.cfg.targets[-1]
    assert (t.shape, t.name, t.mesh_file, t.dimensions_m, t.echo_model) == ("mesh", "part", str(good), (4.0, 2.0, 1.0), "highlights")
    edit(p.form, ("target", "dimensions_m"), (2.0, 2.0, 1.0))
    assert window.state.cfg.targets[-1].dimensions_m == (2.0, 1.0, 0.5)               # width and height follow
    edit(p.form, ("target", "mesh_up"), "y")
    assert window.state.cfg.targets[-1].dimensions_m == (2.0, 0.5, 1.0)
    wait(app, lambda: len(window.scene.preview.targets) == 3 and len(window.scene.preview.targets[2].faces) == 4)

    before = window.state.cfg
    p.form.editors["target", "mesh_file"].line.setText(str(bad))
    p.form.editors["target", "mesh_file"].line.editingFinished.emit()
    assert not window.panel.valid and not window.act_run.isEnabled() and "not an STL file" in window.panel.problem.text()
    assert window.state.cfg == before
    p.form.editors["target", "mesh_file"].line.setText(str(good))
    p.form.editors["target", "mesh_file"].line.editingFinished.emit()
    assert window.panel.valid


def test_fields_follow_the_shape_and_shared_values_stay(window):
    p = window.panel.targets
    f = p.form
    edit(f, ("target", "position_ned_m"), (15.0, 2.0, 18.0))
    edit(f, ("target", "velocity_ned_mps"), (0.5, 0.0, 0.0))
    edit(f, ("target", "target_strength_db"), -17.0)

    def shown():
        return {k[1] for k, (_, row) in f._rows.items() if f._form.isRowVisible(row)}

    mesh = {"mesh_file", "mesh_forward", "mesh_up", "mesh_fit", "mesh_pivot"}
    turn = {"heading_deg", "pitch_deg", "roll_deg"}
    solid = {"dimensions_m", "echo_model", "num_highlights"}
    always = {"id", "name", "position_ned_m", "velocity_ned_mps", "target_strength_db", "shape"}
    for shape, want in (("fish", solid | turn), ("cylinder", solid | turn | {"cylinder_axis"}), ("sphere", solid),
                        ("mesh", solid | turn | mesh), ("diver", solid | turn), ("point", set())):
        edit(f, ("target", "shape"), shape)
        assert shown() == always | want, shape
        assert window.panel.valid == (shape != "mesh")                                # a model needs its file
        t = p.items[p.row]
        assert (t["position_ned_m"], t["velocity_ned_mps"], t["target_strength_db"]) == ((15, 2, 18), (0.5, 0, 0), -17)
    edit(f, ("target", "shape"), "mesh")
    edit(f, ("target", "mesh_fit"), "scale")
    assert "mesh_scale" in shown() and "dimensions_m" not in shown()


def test_models_are_drawn_quickly_from_every_side(window, app):
    from fls_sim.core.config.presets import target_library

    window.scene3d.set_preview(scene_preview(target_library()))
    window.tabs.setCurrentWidget(window.scene3d)
    canvas = window.scene3d.canvas
    canvas.camera.center, canvas.camera.distance = np.array([24.0, 0.0, 18.0]), 12.0
    canvas.selected = "DIVER"
    for _ in range(8):
        canvas.orbit(45, 0)
        colors = pixels(canvas).reshape(-1, 3)
        assert np.sum((colors[:, 0] > 120) & (colors[:, 1] < 90) & (colors[:, 2] < 60)) > 50     # some target is in view
    canvas.camera.center, canvas.camera.distance = np.array([42.0, 9.0, 17.75]), 1.2             # inside the wreck
    canvas.grab()

def slow_comparison(window, app):
    """Start a comparison that would take minutes, and return once it is at work on the first slow image."""
    for name, value in (("sbl_iterations", 500), ("iaa_iterations", 100)):
        path = ("imaging", "beamformer", name)
        edit(form_with(window, path), path, value)
    edit(form_with(window, ("imaging", "num_beams")), ("imaging", "num_beams"), 512)
    window.compare_view.set_checked(["das", "iaa", "sbl"])
    window.compare()
    wait(app, lambda: "beamforming: IAA" in window.stage.text())


def test_cancel_answers_at_once_and_drops_late_images(window, app):
    view, got = window.compare_view, []
    slow_comparison(window, app)
    view.imageReady.connect(got.append)
    window.act_cancel.trigger()
    assert window.stage.text() == "Comparison: cancelling..." and not window.act_cancel.isEnabled()
    assert not view.start.isEnabled()
    window._compared.emit(view.items["das"])                  # as if it was on its way
    window.act_cancel.trigger()
    t = time.perf_counter()
    wait(app, lambda: not window.runner.busy)
    assert time.perf_counter() - t < 10 and got == []         # minutes without cooperation; well below 1 s on an idle machine
    assert window.stage.text() == "Comparison cancelled" and view.start.isEnabled() and window.act_run.isEnabled()
    assert set(view.items) == {"das"}

    # The next comparison goes on with the same ping.
    ping, done = view.items["das"].ping, view.items["das"]
    assert window.state.results.ping is ping
    view.set_checked(["das", "cf"])
    window.compare()
    assert window.runner.busy
    wait(app, lambda: not window.runner.busy and len(view._plots) == 2)
    assert view.items["das"] is done and view.items["cf"].ping is ping


def test_cancelled_comparison_of_a_new_scene_keeps_the_old_results(window, app):
    window.verify()
    wait(app, lambda: not window.runner.busy and window.imaging.display is not None)
    old = window.state.results
    edit(form_with(window, ("seed",)), ("seed",), "99")
    slow_comparison(window, app)
    window.act_cancel.trigger()
    wait(app, lambda: not window.runner.busy)
    view = window.compare_view
    assert window.state.results is old and window.imaging.display is not None
    ping = view.items["das"].ping
    assert ping is not old.ping and window._usable_ping() is ping and view.nodes["das"].text(1) != "changed"
    edit(form_with(window, ("seed",)), ("seed",), str(old.cfg.seed))
    assert window._usable_ping() is old.ping


def test_comparison_keeps_only_what_it_shows(window, app):
    import gc
    import weakref

    view = window.compare_view
    view.set_checked(["das", "cf"])
    pings = []
    for seed in ("5", "6", "7"):
        edit(form_with(window, ("seed",)), ("seed",), seed)
        window.compare()
        wait(app, lambda: not window.runner.busy and len(view._plots) == 2)
        pings.append(weakref.ref(window.state.results.ping))
    item = view.items["das"]
    assert item.image.data.dtype == np.float32 and len(item.display.levels) == 1
    # Background jobs for the 3D, waveform and imaging views hold their ping until they finish.
    for job in (window.scene3d.job, window.waveforms.job, window.imaging.job):
        assert job._pool.waitForDone(60_000)
    wait(app, lambda: window.scene3d.canvas.drape is not None)
    app.sendPostedEvents(None, QtCore.QEvent.Type.DeferredDelete)
    app.processEvents()
    del item
    gc.collect()
    assert [p() is None for p in pings] == [True, True, False]


def test_redrawing_a_comparison_frees_the_old_plots(window, app):
    """Every plot holds its image, and a comparison redraws all of them for every image that arrives."""
    import gc
    import weakref

    view = window.compare_view
    view.set_checked(["das", "cf", "slsc"])
    window.compare()
    wait(app, lambda: not window.runner.busy and len(view._plots) == 3)
    old = [weakref.ref(q) for pair in view._plots.values() for q in pair]
    view._plots["cf"][0].vb.sigRangeChangedManually.emit([True, True])                # what the mouse wheel does
    assert view._zoom is not None
    view.draw()
    app.sendPostedEvents(None, QtCore.QEvent.Type.DeferredDelete)
    app.processEvents()
    gc.collect()
    assert len(view._plots) == 3 and [q() for q in old] == [None] * 6


@pytest.mark.parametrize("state", ["idle", "run", "compare", "cancelling"])
def test_closing_never_waits_long(window, app, state):
    if state == "run":
        edit(form_with(window, ("reverberation", "scatterers_per_cell")), ("reverberation", "scatterers_per_cell"), 400)
        window.run()
        wait(app, lambda: window.progress.value() > 10)
    elif state != "idle":
        slow_comparison(window, app)
    if state == "cancelling":
        window.act_cancel.trigger()
    window._saved = window.state.cfg
    ended = []
    window.closed.connect(lambda: ended.append(window.runner.busy))
    t = time.perf_counter()
    window.close()
    assert time.perf_counter() - t < main_window.CLOSE_LIMIT_S + 2 and ended == [False] and not window.isVisible()
    assert not workers._abandoned                                # everything really ended
    app.processEvents()                                         # late signals of the worker do no harm
    window.runner.start("late", lambda **_: None)
    window.imaging.job.submit(lambda: ended.append("late"))
    assert not window.runner.busy and window.imaging.job.shutdown(1000) and ended == [False]


def test_closing_gives_up_on_work_that_does_not_stop(window, app, monkeypatch):
    """For example a compilation of the kernels, which nothing can interrupt."""
    monkeypatch.setattr(main_window, "CLOSE_LIMIT_S", 0.2)
    release, at_work = threading.Event(), threading.Barrier(3)

    def stubborn(**_):
        at_work.wait(30)
        release.wait(60)

    window.runner.start("stubborn", stubborn)
    window.warmer.submit(stubborn)
    at_work.wait(30)
    window.warmer.submit(lambda: workers._abandoned.append("a waiting job started"))
    t = time.perf_counter()
    window.close()
    assert time.perf_counter() - t < 3
    (thread, _), pool = workers._abandoned
    release.set()
    assert thread.wait(10_000) and pool.waitForDone(10_000)
    app.processEvents()
    workers._abandoned.clear()


@pytest.mark.parametrize("state", ["start", "run", "compare"])
def test_no_process_stays_behind(state, tmp_path):
    """The real program with cold kernels, closed in the middle of something."""
    import subprocess
    import sys

    env = {**os.environ, "NUMBA_CACHE_DIR": str(tmp_path)}
    with subprocess.Popen([sys.executable, "-m", "fls_sim.gui", "shadow_demo", "--smoke-test", state], stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, text=True, env=env) as p:
        try:
            assert p.stdout.readline().strip() == "closing"
            t = time.perf_counter()
            _, errors = p.communicate(timeout=60)
        finally:
            p.kill()
    assert p.returncode == 0 and "Traceback" not in errors, errors
    assert time.perf_counter() - t < main_window.CLOSE_LIMIT_S + 5
