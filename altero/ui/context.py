"""Objects shared by every Altero page."""

from __future__ import annotations

from PySide6.QtCore import QObject, Signal

from altero.config import Settings
from altero.face_engine import FaceEngine
from altero.voice_engine import VoiceEngine


class AppContext(QObject):
    # Fired with a key ("source", "camera", "face", "voice_toggle", ...) when
    # one page changes a setting another page also shows.
    changed = Signal(str)
    status = Signal(str)

    def __init__(self, settings: Settings):
        super().__init__()
        self.settings = settings
        self.face = FaceEngine(settings.face, self)
        self.voice = VoiceEngine(settings.voice, self)
        self.include_face = True
        self.include_voice = settings.voice.enabled
        self.cameras: list[str] = []
        self.face.status.connect(self.status)
        self.voice.status.connect(self.status)

    def notify(self, key: str) -> None:
        self.settings.save()
        self.changed.emit(key)
