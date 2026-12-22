"""Exported MATLAB code: complete, consistent with the registry and, where MATLAB is installed, equal to Python."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pytest
from scipy.io import loadmat

from fls_sim.core.beamforming.registry import ALGORITHMS
from fls_sim.core.config import SimConfig
from fls_sim.core.config.models import BeamformerConfig
from fls_sim.core.config.presets import baseline, golden_reference
from fls_sim.core.engine import simulate
from fls_sim.core.export import export_matlab, matlab_script
from fls_sim.core.export.matlab import SOURCE, _literal
from fls_sim.core.processing.imaging import form_images

FILES = {p.stem: p.read_text() for p in SOURCE.glob("*.m")}


def find_matlab() -> str | None:
    """``FLS_MATLAB``, the search path, or the newest installation in /Applications."""
    apps = sorted(Path("/Applications").glob("MATLAB_R*.app/bin/matlab"))
    return os.environ.get("FLS_MATLAB") or shutil.which("matlab") or (str(apps[-1]) if apps else None)


def test_every_algorithm_has_one_file():
    assert {n[3:] for n in FILES if n.startswith("bf_")} == set(ALGORITHMS)
    for name, text in FILES.items():
        assert re.match(rf"function [^\n]*\b{name}\(", text), name
        assert text.isascii() and "\t" not in text and max(map(len, text.splitlines())) <= 120, name


def test_functions_call_only_functions_that_are_exported():
    for name, text in FILES.items():
        code = "\n".join(line.split("%")[0] for line in text.splitlines())
        assert set(re.findall(r"\bfls_\w+(?=\()", code)) <= set(FILES), name


@pytest.mark.parametrize("key", ALGORITHMS)
def test_files_read_exactly_the_parameters_of_their_algorithm(key):
    def used(name, seen):
        code = "\n".join(line.split("%")[0] for line in FILES[name].splitlines())
        found = set(re.findall(r"\bp\.(\w+)", code))
        for f in set(re.findall(r"\bfls_\w+(?=\()", code)) - seen - {"fls_pulse_spectrum", "fls_compress"}:
            found |= used(f, seen | {f})
        return found

    # The runner reads the parameters of the shaded beamformer and sets the last three itself.
    want = set() if key == "shaded" else set(ALGORITHMS[key].params)
    assert used(f"bf_{key}", set()) - {"cell_phase", "sin_bearing", "sine_cell"} == want


def test_script_holds_every_parameter():
    cfg = baseline()
    cfg.imaging.beamformer.diagonal_loading = 0.123456789012345
    text = matlab_script(cfg, ["mvdr", "das"])
    assert "methods = {'mvdr', 'das'};" in text and "p.diagonal_loading = 0.123456789012345;" in text
    for name in set(BeamformerConfig.model_fields) - {"method"}:
        assert len(re.findall(rf"^p\.{name} = ", text, re.M)) == 1, name
    with pytest.raises(ValueError, match="unknown beamformer"):
        matlab_script(cfg, ["nope"])


def test_literals():
    assert [_literal(v) for v in (True, 3, 0.1, "it's", [1.0, 2.5])] == ["true", "3", "0.1", "'it''s'", "[1.0 2.5]"]
    assert _literal(np.array([[1.0, 2.0], [3.0, 4.0]])) == "[1.0 2.0; 3.0 4.0]"


def test_export_without_data(tmp_path):
    files = export_matlab(baseline(), tmp_path / "code")
    assert files[0].name == "run_beamforming.m" and {f.stem for f in files[1:]} == set(FILES)
    assert not (tmp_path / "code" / "ping.mat").exists()


def small_scene(**changes) -> SimConfig:
    d = golden_reference().model_dump()
    d["array"]["num_elements"] = 24
    d["transmitter"]["offset_array_m"] = (0.02, 0.01, 0.05)
    d["targets"] = [{"id": f"T{i}", "position_ned_m": (12 * np.sqrt(1 - u * u), 12 * u, 10.0), "target_strength_db": ts}
                    for i, (u, ts) in enumerate(((0.21, -10.0), (0.3, -16.0)))]
    d["receiver"]["record_range_m"] = 15.0
    d["imaging"].update(min_range_m=11.8, max_range_m=12.2, num_beams=41, sector_deg=70.0, array_shading="taylor",
                        taylor_sll_db=28.0)
    d["imaging"]["beamformer"].update(rcb_uncertainty=0.05, adaptive_channels=12, slsc_kernel=2)
    for section, values in changes.items():
        d[section].update(values)
    return SimConfig.model_validate(d)


@pytest.mark.slow
@pytest.mark.skipif(find_matlab() is None, reason="needs MATLAB")
def test_matlab_images_equal_python(tmp_path):
    cases = {"lfm": small_scene(), "cw": small_scene(waveform={"kind": "cw", "taper": 0.3},
                                                     imaging={"array_shading": "chebyshev", "range_step_m": 0.02}),
             "hfm": small_scene(waveform={"kind": "hfm", "sweep": "down"},
                                imaging={"array_shading": "blackman", "range_window": "hann"})}
    pings = {name: simulate(cfg) for name, cfg in cases.items()}
    for name, cfg in cases.items():
        export_matlab(cfg, tmp_path / name, ping=pings[name], methods=ALGORITHMS)
    command = "; ".join(f"run('{(tmp_path / name / 'run_beamforming.m').as_posix()}'); clear; close all" for name in cases)
    done = subprocess.run([find_matlab(), "-batch", "set(0,'DefaultFigureVisible','off'); " + command],
                          capture_output=True, text=True, timeout=600)
    assert done.returncode == 0, done.stdout[-3000:] + done.stderr[-3000:]
    wrong = []
    for name, cfg in cases.items():
        got = loadmat(tmp_path / name / "images.mat", squeeze_me=True, struct_as_record=False)
        for im in form_images(pings[name], cfg, ALGORITHMS):
            y = getattr(got["images"], im.method)
            assert getattr(got["quantities"], im.method) == im.quantity and y.shape == im.data.shape
            np.testing.assert_allclose(got["range_m"], im.range_m)
            np.testing.assert_allclose(got["sin_bearing"], im.sin_bearing, atol=1e-12)
            error = np.abs(y - im.data).max() / np.abs(im.data).max()
            if error > 2e-3:
                wrong.append(f"{name} {im.method}: {error:.3g}")
    assert not wrong, wrong
