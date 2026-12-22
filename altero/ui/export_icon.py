"""Write altero/assets/altero.ico (used by the desktop shortcut)."""

from __future__ import annotations

import sys

from PySide6.QtGui import QGuiApplication

from altero.paths import ASSETS_DIR


def main() -> int:
    app = QGuiApplication(sys.argv)  # noqa: F841 - pixmaps need an application
    from altero.ui.icon import _render

    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    target = ASSETS_DIR / "altero.ico"
    ok = _render(256).save(str(target), "ICO")
    print(target if ok else "could not write icon")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
