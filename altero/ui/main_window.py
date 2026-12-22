"""Altero main window: sidebar navigation over the five pages."""

from __future__ import annotations

from PySide6.QtCore import QByteArray, Qt
from PySide6.QtWidgets import (
    QButtonGroup,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from altero import __version__
from altero.ui.context import AppContext
from altero.ui.face_page import FacePage
from altero.ui.files_page import FilesPage
from altero.ui.studio_page import StudioPage
from altero.ui.system_page import SystemPage
from altero.ui.voice_page import VoicePage


class MainWindow(QMainWindow):
    def __init__(self, ctx: AppContext):
        super().__init__()
        self.ctx = ctx
        self.setWindowTitle("Altero")
        self.setMinimumSize(1100, 700)
        self.resize(1360, 840)
        if ctx.settings.window_geometry:
            self.restoreGeometry(QByteArray.fromBase64(ctx.settings.window_geometry.encode()))

        root = QWidget()
        layout = QHBoxLayout(root)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.setCentralWidget(root)

        sidebar = QWidget()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(200)
        side = QVBoxLayout(sidebar)
        side.setContentsMargins(0, 0, 0, 12)
        side.setSpacing(2)
        brand = QLabel("ALTERO")
        brand.setObjectName("brand")
        tag = QLabel("FACE // VOICE")
        tag.setObjectName("brandTag")
        side.addWidget(brand)
        side.addWidget(tag)

        self.stack = QStackedWidget()
        self.pages = [
            ("STUDIO", StudioPage(ctx)),
            ("FACE", FacePage(ctx)),
            ("VOICE", VoicePage(ctx)),
            ("FILES", FilesPage(ctx)),
            ("SYSTEM", SystemPage(ctx)),
        ]
        group = QButtonGroup(self)
        group.setExclusive(True)
        for i, (name, page) in enumerate(self.pages):
            btn = QPushButton(name)
            btn.setObjectName("nav")
            btn.setCheckable(True)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _checked, idx=i: self.stack.setCurrentIndex(idx))
            group.addButton(btn, i)
            side.addWidget(btn)
            self.stack.addWidget(page)
        group.button(0).setChecked(True)
        side.addStretch(1)
        version = QLabel(f"v{__version__}")
        version.setObjectName("muted")
        version.setContentsMargins(21, 0, 0, 0)
        side.addWidget(version)

        layout.addWidget(sidebar)
        layout.addWidget(self.stack, 1)

        self.statusBar().showMessage("Starting engines…")
        ctx.status.connect(lambda text: self.statusBar().showMessage(text, 15000))

    def closeEvent(self, event) -> None:
        self.statusBar().showMessage("Shutting down…")
        self.ctx.settings.window_geometry = bytes(self.saveGeometry().toBase64()).decode()
        self.ctx.settings.save()
        self.ctx.face.shutdown()
        self.ctx.voice.shutdown()
        event.accept()
