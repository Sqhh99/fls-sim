# PyInstaller recipe for Windows and macOS. From the repository root:
#   pip install ".[fast,gui,build]"
#   pyinstaller packaging/fls-sim.spec --noconfirm
# The result holds the desktop program (fls-sim-gui) and the command line (fls-sim) side by side.
import sys
from pathlib import Path

import fls_sim

ROOT = Path(SPECPATH).parent
ASSETS = ROOT / "src" / "fls_sim" / "gui" / "assets"
MATLAB = (str(ROOT / "src" / "fls_sim" / "core" / "export" / "matlab_code"), "fls_sim/core/export/matlab_code")
MODELS = (str(ROOT / "src" / "fls_sim" / "core" / "geometry" / "models"), "fls_sim/core/geometry/models")
ICON = str(ASSETS / "icon.png")
NAME = "FLS Simulator"

a = Analysis(
    [str(ROOT / "packaging" / "gui_entry.py")],
    datas=[(str(ASSETS), "fls_sim/gui/assets"), (str(ROOT / "LICENSE"), "."), (str(ROOT / "configs"), "configs"),
           MATLAB, MODELS],
    # Imported by name at run time.
    hiddenimports=["fls_sim.core.kernels.numba_ops", "fls_sim.core.geometry.numba_rays", "numba"],
    excludes=["torch", "matplotlib", "tkinter", "IPython", "pytest", "PIL", "PySide6.QtWebEngineCore", "PySide6.QtQml",
              "PySide6.QtQuick", "PySide6.QtPdf", "PySide6.QtMultimedia"],
)
c = Analysis([str(ROOT / "packaging" / "cli_entry.py")], datas=[MATLAB, MODELS],
             hiddenimports=["fls_sim.core.kernels.numba_ops", "fls_sim.core.geometry.numba_rays", "numba"],
             excludes=["torch", "matplotlib", "tkinter", "IPython", "pytest", "PIL", "PySide6", "pyqtgraph"])
gui = EXE(PYZ(a.pure), a.scripts, exclude_binaries=True, name="fls-sim-gui", icon=ICON, console=False)
cli = EXE(PYZ(c.pure), c.scripts, exclude_binaries=True, name="fls-sim", icon=ICON, console=True)
folder = COLLECT(gui, a.binaries, a.datas, cli, c.binaries, c.datas, name=NAME)
if sys.platform == "darwin":
    BUNDLE(folder, name=f"{NAME}.app", icon=ICON, bundle_identifier="io.github.sqhh99.fls-sim", version=fls_sim.__version__,
           info_plist={"CFBundleLocalizations": ["en", "ja", "zh_CN"], "CFBundleDevelopmentRegion": "en",
                       "CFBundleExecutable": "fls-sim-gui", "NSHighResolutionCapable": True,
                       "NSRequiresAquaSystemAppearance": True,
                       # PyInstaller hides the app from the Dock because the bundle also holds a console program.
                       "LSBackgroundOnly": False})
