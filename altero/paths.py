"""Filesystem locations used by Altero."""

from __future__ import annotations

import os
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
FACE_DIR = REPO_ROOT / "face"
FACE_MODELS_DIR = FACE_DIR / "models"
VOICE_DIR = REPO_ROOT / "voice"
VOICE_BIN_DIR = VOICE_DIR / "vcclient"
VOICE_SERVER_EXE = VOICE_BIN_DIR / "vcclient-server.exe"
ASSETS_DIR = REPO_ROOT / "altero" / "assets"


def user_data_dir() -> Path:
    """Per-user folder for Altero settings and logs."""
    base = os.environ.get("APPDATA") or str(Path.home() / ".config")
    path = Path(base) / "Altero"
    path.mkdir(parents=True, exist_ok=True)
    return path


SETTINGS_FILE = user_data_dir() / "settings.json"
LOG_DIR = user_data_dir() / "logs"
LOG_DIR.mkdir(parents=True, exist_ok=True)
