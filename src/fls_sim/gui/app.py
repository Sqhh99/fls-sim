"""Entry point of the desktop interface."""

from __future__ import annotations

import argparse
import os
import sys
import tempfile
import traceback
from pathlib import Path

from PySide6 import QtGui, QtWidgets
from PySide6.QtCore import QSettings, QTimer

from ..core.api import ConfigError, load_config
from ..core.config.presets import PRESETS
from . import i18n, theme
from .main_window import MainWindow


CLOSE_TESTS = ("start", "run", "compare")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="fls-sim-gui", description="Desktop interface of the FLS simulator")
    p.add_argument("config", nargs="?", help=f"configuration file, or a built-in scenario ({', '.join(PRESETS)})")
    p.add_argument("--lang", choices=list(i18n.LANGUAGES), help="interface language for this session")
    # Used on packaged builds: verify one ping and quit, or close the window in the middle of something.
    p.add_argument("--smoke-test", nargs="?", const="verify", choices=("verify", *CLOSE_TESTS), help=argparse.SUPPRESS)
    args = p.parse_args(argv)
    cfg = path = None
    if args.config:
        if args.config in PRESETS and not Path(args.config).exists():
            cfg = PRESETS[args.config]()
        else:
            path = Path(args.config)
            try:
                cfg = load_config(path)
            except ConfigError as exc:
                print(f"error: {exc}", file=sys.stderr)
                return 2
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication(sys.argv[:1])
    app.setApplicationName("FLS simulator")
    settings = QSettings("fls-sim", "fls-sim")
    if args.smoke_test:                # leave the user's own settings alone
        settings = QSettings(str(Path(tempfile.mkdtemp()) / "settings.ini"), QSettings.Format.IniFormat)
    i18n.install(app, args.lang or str(settings.value("language", "") or "") or i18n.system_language())
    app.setWindowIcon(QtGui.QIcon(str(Path(__file__).parent / "assets" / "icon.png")))
    theme.apply(app)
    window = MainWindow(cfg, path, settings=settings)
    window.closed.connect(app.exit)            # even if a message or another window is still open

    problems = []

    def report(kind, value, trace) -> None:
        """Errors in the interface itself go to the log instead of vanishing on a hidden console."""
        text = "".join(traceback.format_exception(kind, value, trace)).rstrip()
        problems.append(text)
        print(text, file=sys.stderr)
        window.log(i18n.tr("Unexpected error in the interface:") + "\n" + text)

    sys.excepthook = report
    window.show()
    code = app.exec() if not args.smoke_test else _smoke_test(app, window, problems) if args.smoke_test == "verify" else \
        _close_test(app, window, problems, args.smoke_test)
    settings.sync()
    return code


def _smoke_test(app, window, problems: list[str]) -> int:
    """Simulate and image one ping in the real window, then quit. 0 if everything worked."""
    outcome = []
    window.runner.finished.connect(lambda name, result, *_: outcome.append(result))
    window.imaging.job.done.connect(lambda _: app.quit())
    QTimer.singleShot(0, window.verify)
    QTimer.singleShot(240_000, app.quit)
    app.exec()
    drawn = window.imaging.display is not None
    window.close()
    return 0 if outcome == ["done"] and drawn and not problems else 1


def _close_test(app, window, problems: list[str], state: str) -> int:
    """Close the window while the kernels are prepared, during a simulation or during a slow comparison."""
    def close() -> None:
        if sys.stdout is not None:
            print("closing", flush=True)           # the caller measures the time from here to the end of the process
        window.close()

    def progress(e) -> None:
        if state == "run" or e.message.startswith("beamforming"):
            window.runner.progress.disconnect(progress)
            QTimer.singleShot(500, close)

    if state == "start":
        QTimer.singleShot(200, close)
    else:
        window.runner.progress.connect(progress)
        window.compare_view.set_checked(["mvdr", "esprit", "iaa", "sbl", "l1"])
        QTimer.singleShot(0, window.run if state == "run" else window.compare)
    QTimer.singleShot(120_000, lambda: app.exit(1))
    return app.exec() or int(bool(problems))


def run() -> None:
    """Run the interface as a program of its own.

    The process ends without tearing down Python. At that point the window is closed and the settings are saved, while
    deleting the plot items in arbitrary order crashes now and then. It also ends threads that were given up when the
    window closed, which Python would wait for, so the program never stays behind without a window.
    """
    try:
        code = main()
    except SystemExit as exc:                        # from the command line parser
        code = exc.code if isinstance(exc.code, int) else 1 if exc.code else 0
    except BaseException:
        traceback.print_exc()
        code = 1
    for stream in (sys.stdout, sys.stderr):          # both are None in a windowed program
        if stream is not None:
            stream.flush()
    os._exit(code)


if __name__ == "__main__":
    run()
