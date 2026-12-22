"""System: health checks, routing help, folders and credits."""

from __future__ import annotations

import threading

from PySide6.QtCore import QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from altero import __version__, devices
from altero.paths import FACE_MODELS_DIR, LOG_DIR, user_data_dir
from altero.ui.context import AppContext
from altero.ui.widgets import Card, StatusChip, page_header

VB_CABLE_URL = "https://vb-audio.com/Cable/"


class SystemPage(QWidget):
    _checked = Signal(dict)

    def __init__(self, ctx: AppContext):
        super().__init__()
        self.setObjectName("page")
        self.ctx = ctx

        content = QWidget()
        content.setObjectName("page")
        col = QVBoxLayout(content)
        col.setContentsMargins(24, 20, 24, 24)
        col.setSpacing(14)
        col.addWidget(page_header("SYSTEM", "What Altero found on this PC, and how to route it into other apps."))

        grid = QGridLayout()
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(14)
        col.addLayout(grid)

        checks = Card("CHECKS")
        self.chips = {k: StatusChip(f"{label}: checking…", "busy") for k, label in (
            ("gpu", "NVIDIA GPU"), ("providers", "Face acceleration"), ("ffmpeg", "ffmpeg"),
            ("obs", "OBS Virtual Camera"), ("cable", "Virtual audio cable"), ("voice", "Voice engine"),
        )}
        for chip in self.chips.values():
            checks.body.addWidget(chip)
        recheck = QPushButton("Check again")
        recheck.clicked.connect(self.run_checks)
        checks.body.addWidget(recheck)
        grid.addWidget(checks, 0, 0)

        route = Card("USING ALTERO IN OTHER APPS")
        text = QLabel(
            "<b>Video</b>: turn on <i>Send to virtual camera</i>, then choose <b>OBS Virtual Camera</b> "
            "as the camera in Zoom, Meet, Teams, Discord or OBS. Don't start OBS's own virtual camera at the same time.<br><br>"
            "<b>Voice</b>: install a virtual audio cable (VB-Audio Virtual Cable is free). On the Voice page set "
            "<i>Output</i> to <b>CABLE Input</b>, then choose <b>CABLE Output</b> as the microphone in the other app. "
            "Use <i>Monitor</i> if you want to hear yourself.")
        text.setWordWrap(True)
        route.body.addWidget(text)
        cable_btn = QPushButton("Get VB-Audio Virtual Cable")
        cable_btn.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(VB_CABLE_URL)))
        route.body.addWidget(cable_btn)
        grid.addWidget(route, 0, 1)

        folders = Card("FOLDERS")
        for label, path in (("Settings and voice data", user_data_dir()), ("Logs", LOG_DIR), ("Face models", FACE_MODELS_DIR)):
            b = QPushButton(f"Open {label.lower()}")
            b.clicked.connect(lambda _c=False, p=path: QDesktopServices.openUrl(QUrl.fromLocalFile(str(p))))
            folders.body.addWidget(b)
        grid.addWidget(folders, 1, 0)

        about = Card("ABOUT")
        about_text = QLabel(
            f"<b>Altero {__version__}</b><br>"
            "Face engine: <a href='https://github.com/hacksider/Deep-Live-Cam'>Deep-Live-Cam</a> (AGPL-3.0), "
            "using <a href='https://github.com/deepinsight/insightface'>InsightFace</a> models, which are licensed for "
            "non-commercial research use only.<br>"
            "Voice engine: <a href='https://github.com/w-okada/voice-changer'>VCClient</a> by w-okada (MIT). Voice models carry their own terms.<br><br>"
            "<b>Responsible use</b>: only use a face or voice you own or have explicit permission to use. "
            "Tell people when they are seeing or hearing a deepfake. Impersonating someone to deceive or defraud is illegal in most places.")
        about_text.setWordWrap(True)
        about_text.setOpenExternalLinks(True)
        about.body.addWidget(about_text)
        grid.addWidget(about, 1, 1)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 2)
        col.addStretch(1)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        scroll.setWidget(content)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(scroll)

        self._checked.connect(self._show_checks)
        ctx.voice.server_ready.connect(self._on_voice_ready)
        self.run_checks()

    def run_checks(self) -> None:
        for chip in self.chips.values():
            chip.set_state("busy")
        threading.Thread(target=self._check_worker, daemon=True).start()

    def _check_worker(self) -> None:
        result: dict = {}
        gpu = devices.nvidia_gpu()
        result["gpu"] = ("ok", f"NVIDIA GPU: {gpu.name} ({gpu.memory_total_mb // 1024} GB)") if gpu else ("warn", "NVIDIA GPU: not found (face runs on the CPU)")
        try:
            import onnxruntime as ort

            providers = ort.get_available_providers()
            result["providers"] = ("ok", "Face acceleration: CUDA") if "CUDAExecutionProvider" in providers else ("warn", f"Face acceleration: {', '.join(providers)}")
        except Exception as exc:  # noqa: BLE001
            result["providers"] = ("warn", f"Face acceleration: onnxruntime error ({exc})")
        result["ffmpeg"] = ("ok", "ffmpeg: found") if devices.ffmpeg_available() else ("warn", "ffmpeg: missing (needed for video files)")
        result["obs"] = ("ok", "OBS Virtual Camera: installed") if devices.obs_virtual_camera_installed() else ("warn", "OBS Virtual Camera: install OBS Studio")
        cable = devices.virtual_audio_cable()
        result["cable"] = ("ok", f"Virtual audio cable: {cable}") if cable else ("warn", "Virtual audio cable: none found")
        self._checked.emit(result)

    def _show_checks(self, result: dict) -> None:
        for key, (state, text) in result.items():
            self.chips[key].set_state(state, text)
        self._on_voice_ready(self.ctx.voice.client is not None)

    def _on_voice_ready(self, ok: bool) -> None:
        if ok:
            self.chips["voice"].set_state("ok", f"Voice engine: VCClient {self.ctx.voice.info.get('version', '')} running")
        elif not self.ctx.voice.installed():
            self.chips["voice"].set_state("warn", "Voice engine: not installed (run setup.ps1)")
        else:
            self.chips["voice"].set_state("busy", "Voice engine: starting…")
