"""Altero entry point."""

from __future__ import annotations

import sys
import traceback

from altero import bootstrap

bootstrap.prepare()

from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

from altero import APP_NAME, __version__  # noqa: E402
from altero.config import Settings  # noqa: E402
from altero.paths import LOG_DIR  # noqa: E402


def _install_excepthook() -> None:
    log = LOG_DIR / "altero-errors.log"

    def hook(exc_type, exc, tb):
        text = "".join(traceback.format_exception(exc_type, exc, tb))
        try:
            with open(log, "a", encoding="utf-8") as fh:
                fh.write(text + "\n")
        except OSError:
            pass
        sys.__excepthook__(exc_type, exc, tb)

    sys.excepthook = hook


def main() -> int:
    _install_excepthook()
    if sys.platform == "win32":
        import ctypes

        # Own taskbar group and icon instead of python.exe's.
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(f"Altero.Studio.{__version__}")

    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(__version__)
    app.setStyle("Fusion")

    from altero.ui import theme
    from altero.ui.icon import app_icon

    app.setStyleSheet(theme.QSS)
    app.setWindowIcon(app_icon())

    try:
        from altero.ui.context import AppContext
        from altero.ui.main_window import MainWindow

        ctx = AppContext(Settings.load())
        window = MainWindow(ctx)
    except Exception as exc:  # noqa: BLE001
        traceback.print_exc()
        QMessageBox.critical(None, APP_NAME, f"Altero could not start:\n\n{exc}")
        return 1

    window.show()
    ctx.face.warm_up()
    ctx.voice.start_server()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
