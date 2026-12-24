"""Left panel: every configuration section, validated by the core models on each edit."""

from __future__ import annotations

from typing import Any

from PySide6 import QtWidgets
from PySide6.QtCore import Qt, Signal
from pydantic import ValidationError

from ...core.config import models as m
from ..i18n import language, tr, tr_message
from ..state import AppState
from .form import ModelForm, Path
from .labels import label
from .section import Section
from .targets import TargetPanel


class ConfigPanel(QtWidgets.QWidget):
    """Holds the edited values. Only complete, valid configurations reach the application state."""

    validityChanged = Signal(bool)

    def __init__(self, state: AppState, parent=None):
        super().__init__(parent)
        self.state = state
        self.data: dict[str, Any] = {}
        self.valid = True

        platform = ModelForm(m.PlatformConfig, ("platform",))
        array = ModelForm(m.ArrayConfig, ("array",))
        transmit = ModelForm(m.WaveformConfig, ("waveform",))
        transmit.add_model(m.TransmitterConfig, ("transmitter",), tr("Projector"))
        water = ModelForm(m.EnvironmentConfig, ("environment",))
        water.add_model(m.ReverberationConfig, ("reverberation",), tr("Seafloor reverberation"))
        water.add_model(m.NoiseFieldConfig, ("noise_field",), tr("Noise field"))
        faults = ModelForm(m.ImpairmentConfig, ("impairments",))
        receiver = ModelForm(m.ReceiverConfig, ("receiver",))
        imaging = ModelForm(m.ImagingConfig, ("imaging",))
        compute = ModelForm(m.ComputeConfig, ("compute",))
        compute.add_model(m.SimConfig, (), tr("Run"), skip=tuple(k for k in m.SimConfig.model_fields if k not in ("name", "seed")))
        self.forms = [platform, array, transmit, water, faults, receiver, imaging, compute]
        self.targets = TargetPanel()
        self.sections = {
            "platform": Section(tr("Platform"), platform), "array": Section(tr("Array"), array, expanded=True),
            "waveform": Section(tr("Transmit waveform"), transmit), "water": Section(tr("Water and seafloor"), water),
            "targets": Section(tr("Targets"), self.targets, expanded=True),
            "impairments": Section(tr("Hardware impairments"), faults), "receiver": Section(tr("Receiver and ADC"), receiver),
            "imaging": Section(tr("Imaging"), imaging), "compute": Section(tr("Compute and run"), compute)}

        inner = QtWidgets.QWidget()
        col = QtWidgets.QVBoxLayout(inner)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(0)
        for s in self.sections.values():
            col.addWidget(s)
        col.addStretch(1)
        self.scroll = QtWidgets.QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setWidget(inner)
        self.problem = QtWidgets.QLabel()
        self.problem.setObjectName("problem")
        self.problem.setWordWrap(True)
        self.problem.hide()
        outer = QtWidgets.QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addWidget(self.scroll, 1)
        outer.addWidget(self.problem)
        self.setMinimumWidth(320)

        for f in self.forms:
            f.edited.connect(self._on_edit)
        self.targets.edited.connect(self._validate)
        self.load(state.cfg)

    def load(self, cfg: m.SimConfig) -> None:
        """Show a configuration, for example one just opened from a file."""
        self.data = cfg.model_dump()
        for f in self.forms:
            f.load(self.data, ())
        n, e, d = self.data["platform"]["position_ned_m"]
        self.targets.anchor = (n + 50.0, e, d)
        self.targets.load(self.data["targets"])
        self._validate()

    def set_value(self, path: Path, value: Any) -> None:
        """Change one field from another view."""
        for f in self.forms:
            if path in f.editors:
                f.editors[path].set_value(value)
                f.refresh_visibility()
        self._on_edit(path, value)

    def commit(self) -> None:
        """Take over a value that is still being typed."""
        w = QtWidgets.QApplication.focusWidget()
        if w is not None and self.isAncestorOf(w):
            w.clearFocus()

    def _on_edit(self, path: Path, value: Any) -> None:
        node = self.data
        for key in path[:-1]:
            node = node[key]
        node[path[-1]] = value
        if path == ("platform", "position_ned_m"):
            self.targets.anchor = (value[0] + 50.0, value[1], value[2])
        self._validate()

    def _validate(self) -> None:
        for f in (*self.forms, self.targets.form):
            f.show_problem(None, None)
        try:
            cfg = m.SimConfig.model_validate(self.data)
        except ValidationError as exc:
            self._show_errors(exc)
            return
        bad = self.targets.model_problems()
        if bad:
            for i, text in bad:
                if i == self.targets.row:
                    self.targets.form.show_problem(("target", "mesh_file"), text)
            self._show_lines([f"{tr('Target {id}', id=self.targets.items[i]['id'])}: {text}" for i, text in bad])
            return
        self.problem.hide()
        self._set_valid(True)
        self.state.set_config(cfg)

    def _show_errors(self, exc: ValidationError) -> None:
        lines = []
        for err in exc.errors():
            loc = tuple(str(q) for q in err["loc"])
            text = tr_message(err["msg"].removeprefix("Value error, "))
            if loc[:1] == ("targets",) and len(loc) > 1:
                i = int(loc[1])
                if i == self.targets.row:
                    self.targets.form.show_problem(("target", *loc[2:]), text)
                where = tr("Target {id}", id=self.targets.items[i]["id"] or i + 1)
                if len(loc) > 2:
                    field = label(loc[2])
                    where += ", " + (field.lower() if language() == "en" else field)
            else:
                for f in self.forms:
                    f.show_problem(loc, text)
                field = next((q for q in reversed(loc) if not q.isdigit()), "")
                where = label(field) if len(loc) > 1 else ""
            lines.append(f"{where}: {text}" if where else text)
        self._show_lines(lines)

    def _show_lines(self, lines: list[str]) -> None:
        more = "\n" + tr("and {count} more", count=len(lines) - 3) if len(lines) > 3 else ""
        self.problem.setText("\n".join(lines[:3]) + more)
        self.problem.show()
        self._set_valid(False)

    def _set_valid(self, ok: bool) -> None:
        if ok != self.valid:
            self.valid = ok
            self.validityChanged.emit(ok)
