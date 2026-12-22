"""Altero settings, stored as JSON in %APPDATA%\\Altero\\settings.json."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field, fields
from typing import Any

from altero.paths import SETTINGS_FILE


@dataclass
class FaceSettings:
    source_path: str = ""
    camera_index: int = 0
    resolution: tuple[int, int] = (640, 480)
    det_size: int = 640
    mirror: bool = True
    many_faces: bool = False
    opacity: int = 100            # percent
    sharpness: int = 0            # tenths, 0..50 (engine value 0.0..5.0)
    forehead: int = 0             # percent of forehead kept from the camera (0 = full swap)
    mouth_mask: int = 0           # percent, 0 = off
    enhancer: str = "none"        # none | gfpgan | gpen256 | gpen512
    poisson_blend: bool = False
    color_correction: bool = False
    async_swap: bool = False
    show_fps: bool = False
    virtual_camera: bool = True   # send output to OBS Virtual Camera
    execution_provider: str = "cuda"


@dataclass
class VoiceSettings:
    # Model, pitch, devices and the other conversion settings are stored by
    # the VCClient server itself (per model and globally), so Altero only
    # keeps what the server does not know about.
    enabled: bool = True
    gpu_adapter_name: str = ""     # preferred DirectML adapter; "" = auto (non-NVIDIA first)
    first_run_done: bool = False


@dataclass
class FileSettings:
    nsfw_filter: bool = True
    keep_fps: bool = True
    keep_audio: bool = True
    video_encoder: str = "libx264"
    video_quality: int = 18
    last_output_dir: str = ""


@dataclass
class Settings:
    face: FaceSettings = field(default_factory=FaceSettings)
    voice: VoiceSettings = field(default_factory=VoiceSettings)
    files: FileSettings = field(default_factory=FileSettings)
    window_geometry: str = ""

    # -- persistence -----------------------------------------------------

    def save(self) -> None:
        tmp = SETTINGS_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(asdict(self), indent=2), encoding="utf-8")
        tmp.replace(SETTINGS_FILE)

    @classmethod
    def load(cls) -> "Settings":
        try:
            data = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return cls()
        settings = cls()
        for name, sub in (("face", settings.face), ("voice", settings.voice), ("files", settings.files)):
            _merge(sub, data.get(name, {}))
        if isinstance(data.get("window_geometry"), str):
            settings.window_geometry = data["window_geometry"]
        return settings


def _merge(target: Any, values: dict) -> None:
    """Copy known keys whose type matches the default; ignore anything else."""
    if not isinstance(values, dict):
        return
    for f in fields(target):
        if f.name not in values:
            continue
        current = getattr(target, f.name)
        value = values[f.name]
        if isinstance(current, tuple) and isinstance(value, list):
            value = tuple(value)
        if current is None or value is None or isinstance(value, type(current)) or (
            isinstance(current, float) and isinstance(value, int)
        ):
            setattr(target, f.name, value)
