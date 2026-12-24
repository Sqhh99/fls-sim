"""The Japanese and Chinese catalogs must cover the interface and the messages of the engine."""

import ast
import os
import string
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")
pytest.importorskip("pyqtgraph")

from pydantic import BaseModel  # noqa: E402
from PySide6 import QtCore, QtWidgets  # noqa: E402

import fls_sim  # noqa: E402
from fls_sim.core.api import ALGORITHMS, FAMILIES, LIBRARY  # noqa: E402
from fls_sim.core.config import SimConfig  # noqa: E402
from fls_sim.core.config.models import TargetConfig  # noqa: E402
from fls_sim.core.config.presets import PRESETS  # noqa: E402
from fls_sim.gui import i18n, main_window, theme  # noqa: E402
from fls_sim.gui.locales import ja, zh  # noqa: E402
from fls_sim.gui.panels import labels, targets  # noqa: E402
from fls_sim.gui.views import compare, imaging, scene3d, waveform  # noqa: E402

ROOT = Path(fls_sim.__file__).parent
CATALOGS = pytest.mark.parametrize("catalog", [ja, zh], ids=["ja", "zh"])
# Names and symbols that are the same in every language.
SAME = {"LFM", "HFM", "CW", "Thorp", "Francois-Garrison", "Hann", "Taylor", "PyTorch (GPU)", "Numba (CPU)", "NumPy (CPU)",
        "1 + 2v/c", "(c + v)/(c - v)", "pH", "Viridis", "Inferno", "Cividis", "TS (dB)", "", "Hamming", "Blackman", "Chebyshev",
        "CF-DAS", "GCF-DAS", "PCF-DAS", "SCF-DAS", "DMAS", "DS-DMAS", "p-DAS", "SLSC", "CLEAN", "MVDR (Capon)", "APES", "ESB-MVDR",
        "MUSIC", "ESPRIT", "iMAP", "IAA", "SBL", "OMP", "X", "Y", "Z", "\u2212X", "\u2212Y", "\u2212Z"}
# Raised for programming errors or by the command line, never shown in the interface.
INTERNAL = ("unknown kernel", "unknown source", "override ", "unknown configuration field", "not valid ", "7 is not an exported ping",
            "7 holds 7 values", "ping.mat holds no", "no passband ping.bin")


@pytest.fixture
def lang():
    yield i18n.set_language
    i18n.set_language("en")


def calls(folder: str):
    for path in sorted((ROOT / folder).rglob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call):
                yield node, getattr(node.func, "id", None) or getattr(node.func, "attr", None)


def literals(node):
    """Text of a string or f-string, with 7 for every value; both sides of a conditional."""
    values = {"tag": "at 7 deg"}
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        yield node.value
    elif isinstance(node, ast.JoinedStr):
        yield "".join(v.value if isinstance(v, ast.Constant) else values.get(getattr(v.value, "id", ""), "7")
                      for v in node.values)
    elif isinstance(node, ast.IfExp):
        yield from literals(node.body)
        yield from literals(node.orelse)


def interface_texts() -> set[str]:
    out = {t for node, name in calls("gui") if name == "tr" for t in literals(node.args[0])}
    out |= {t for node, name in calls("gui") if name == "table" for e in node.args[0].elts for t in literals(e)}
    out |= set(labels.LABELS.values()) | set(labels.EMPTY.values()) | {a for v in labels.AXES.values() for a in v}
    out |= set(targets.COLUMNS) | set(waveform.MODES) | set(theme.colormaps())
    out |= {imaging.CARTESIAN, imaging.POLAR, imaging.RECEIVED, imaging.STRENGTH}
    out |= {main_window.RUN, main_window.VERIFY, main_window.GOLDEN, main_window.EXPORT, main_window.COMPARE, main_window.MATLAB}
    out |= {t.summary for t in LIBRARY.values()}
    out |= set(FAMILIES) | {a.summary for a in ALGORITHMS.values()}
    out |= {compare.OWN_PEAK, compare.COMMON} | set(compare.COLUMNS) | set(compare.TIPS) | set(scene3d.VIEWS)
    out |= {n.replace("_", " ").capitalize() for n in PRESETS}
    out |= {"off", "relative"} | {SimConfig.model_fields[n].description for n in ("name", "seed")}

    def fields(model):
        for name, info in model.model_fields.items():
            a = info.annotation
            if isinstance(a, type) and issubclass(a, BaseModel):
                yield from fields(a)
            elif name not in ("schema_version", "targets"):
                yield labels.LABELS.get(name) or name.replace("_", " ").capitalize()
                yield info.description or ""

    data = {k: v for k, v in SimConfig.model_fields.items() if k != "output"}
    for info in data.values():
        if isinstance(info.annotation, type) and issubclass(info.annotation, BaseModel):
            out |= set(fields(info.annotation))
    return out | set(fields(TargetConfig))


def engine_messages() -> set[str]:
    out = set()
    for node, name in calls("core"):
        if name in ("ValueError", "ConfigError", "ExportError", "MemoryError", "MeshError") and node.args:
            out |= set(literals(node.args[0]))
        elif name == "update" and len(node.args) == 3:
            out |= set(literals(node.args[2]))
        elif name == "Check":
            out |= set(literals(node.args[1]))
            for note in (*node.args[8:9], *(k.value for k in node.keywords if k.arg == "note")):
                out |= set(literals(note))
        elif name == "append" and getattr(node.func.value, "id", "") == "log":
            out |= set(literals(node.args[0]))
    return {m for m in out if not m.startswith(INTERNAL) and m.strip("7: ")}


@CATALOGS
def test_interface_text_is_translated(catalog):
    known = set(catalog.TEXT) | {k.partition("|")[2] for k in catalog.TEXT if "|" in k}
    missing = {t for t in interface_texts() - SAME if t not in known and any(c.isalpha() for c in t)}
    assert not missing
    choices = {v for v in labels.CHOICES.values() if v not in catalog.TEXT and f"choice|{v}" not in catalog.TEXT}
    assert choices <= SAME


@CATALOGS
def test_catalog_has_no_leftovers(catalog):
    used = interface_texts() | set(labels.CHOICES.values())
    assert not {k for k in catalog.TEXT if k.rpartition("|")[2] not in used}


@CATALOGS
def test_placeholders_match(catalog):
    def fields(text):
        return sorted((f, spec) for _, f, spec, _ in string.Formatter().parse(text) if f)

    for source, target in {**catalog.TEXT, **catalog.MESSAGES}.items():
        assert fields(source) == fields(target), source


@pytest.mark.parametrize("code", ["ja", "zh"])
def test_engine_messages_are_translated(lang, code):
    lang(code)
    found = engine_messages()
    assert len(found) > 60
    assert not {m for m in found if i18n.tr_message(m) == m}


def test_messages_keep_their_values(lang):
    text = "the GPU has too little free memory for the element spectra; used spectral-numba instead"
    assert i18n.tr_message(text) == text
    lang("zh")
    assert i18n.tr_message("noise draw 3 of 50") == "噪声抽样 3/50"
    assert "GPU 可用显存" in i18n.tr_message(text) and "spectral-numba" in i18n.tr_message(text)
    assert i18n.tr_message("something new") == "something new"
    assert (i18n.tr("Down"), i18n.tr("Down", "choice")) == ("下", "降频")


@pytest.mark.parametrize("code,tab,problem", [("ja", "シーン", "割り切る"), ("zh", "场景", "必须能整除")])
def test_window_in_another_language(lang, small, tmp_path, code, tab, problem):
    from test_gui import edit, form_with, wait

    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    theme.apply(app)
    lang(code)
    settings = QtCore.QSettings(str(tmp_path / "s.ini"), QtCore.QSettings.Format.IniFormat)
    w = main_window.MainWindow(small, settings=settings, warm=False)
    try:
        assert w.tabs.tabText(0) == tab
        path = ("receiver", "iq_sample_rate_hz")
        edit(form_with(w, path), path, 47000.0)
        assert problem in w.panel.problem.text()
        edit(form_with(w, path), path, 50000.0)
        w.verify()
        wait(app, lambda: not w.runner.busy and w.imaging.display is not None)
        for i in range(w.imaging.view.count()):              # views are chosen by key, not by their text
            w.imaging.view.setCurrentIndex(i)
            assert w.imaging.cartesian == (i == 0)
        for i, mode in enumerate(waveform.MODES):
            w.waveforms.mode.setCurrentIndex(i)
            wait(app, lambda m=mode: w.waveforms._layout is not None and w.waveforms._layout[0] == m)
        w.choose_language("en")
        assert settings.value("language") == "en"
        for box in w.findChildren(QtWidgets.QMessageBox):
            box.close()
    finally:
        w._saved = w.state.cfg
        w.panel.valid = True
        w.close()
        app.processEvents()
