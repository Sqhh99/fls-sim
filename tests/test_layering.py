"""The engine must work without Qt, and without the optional accelerators."""

import ast
import subprocess
import sys
from pathlib import Path

import fls_sim

ROOT = Path(fls_sim.__file__).parent


def test_core_never_mentions_qt_or_the_gui():
    for path in (ROOT / "core").rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            names = [a.name for a in node.names] if isinstance(node, ast.Import) else (
                [node.module or ""] if isinstance(node, ast.ImportFrom) else [])
            for n in names:
                assert not any(b in n.lower() for b in ("pyside", "pyqt", "qtpy", "matplotlib")), f"{path}: {n}"
                assert "gui" not in n.split("."), f"{path}: {n}"


def test_runs_with_qt_numba_and_torch_blocked():
    code = """
import sys
class Block:
    def find_spec(self, name, path=None, target=None):
        if name.split(".")[0] in ("PySide6", "pyqtgraph", "numba", "torch", "cupy"):
            raise ModuleNotFoundError(name)
sys.meta_path.insert(0, Block())
from fls_sim.core.api import *
from fls_sim.core.config import apply_overrides
from fls_sim.core.config.presets import golden_reference
cfg = apply_overrides(golden_reference(), ["array.num_elements=8", "receiver.record_range_m=15", "imaging.max_range_m=15",
    "imaging.num_beams=8", "reverberation.enabled=true", "reverberation.max_range_m=12", "targets.0.position_ned_m=[11,0,10]"])
p = simulate(cfg)
assert p.stats.backend == "numpy", p.stats
form_image(p, cfg)
print(measure(p, cfg, sidelobes=False)[0].target.range_error_m)
"""
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    assert abs(float(out.stdout)) < 0.01
