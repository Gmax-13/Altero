"""Hardware and routing checks shown on the Altero dashboard."""

from __future__ import annotations

import os
import platform
import shutil
import subprocess
from dataclasses import dataclass


@dataclass
class GpuInfo:
    name: str
    memory_total_mb: int
    memory_used_mb: int


def list_cameras() -> list[str]:
    """Camera names in DirectShow order, which is the index VideoCapturer expects."""
    if platform.system() == "Windows":
        try:
            from pygrabber.dshow_graph import FilterGraph

            return list(FilterGraph().get_input_devices())
        except Exception:
            return []
    return [f"Camera {i}" for i in range(2)]


def nvidia_gpu() -> GpuInfo | None:
    exe = shutil.which("nvidia-smi")
    if not exe:
        return None
    try:
        out = subprocess.run(
            [exe, "--query-gpu=name,memory.total,memory.used", "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=5,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        ).stdout.strip().splitlines()
    except (OSError, subprocess.SubprocessError):
        return None
    if not out:
        return None
    name, total, used = [part.strip() for part in out[0].split(",")]
    return GpuInfo(name=name, memory_total_mb=int(total), memory_used_mb=int(used))


def ffmpeg_available() -> bool:
    return shutil.which("ffmpeg") is not None and shutil.which("ffprobe") is not None


def obs_virtual_camera_installed() -> bool:
    """OBS Studio 26+ registers its virtual camera DirectShow filter on install."""
    if platform.system() != "Windows":
        return False
    roots = [os.environ.get("ProgramFiles", r"C:\Program Files"), os.environ.get("ProgramFiles(x86)", "")]
    for root in roots:
        if root and os.path.isfile(os.path.join(root, "obs-studio", "data", "obs-plugins", "win-dshow", "obs-virtualcam-module64.dll")):
            return True
    return "OBS Virtual Camera" in list_cameras()


def audio_endpoints() -> list[str]:
    """Names of Windows audio endpoints (used to spot a virtual audio cable)."""
    if platform.system() != "Windows":
        return []
    try:
        out = subprocess.run(
            ["powershell", "-NoProfile", "-Command",
             "Get-PnpDevice -Class AudioEndpoint -Status OK | Select-Object -ExpandProperty FriendlyName"],
            capture_output=True, text=True, timeout=10,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return []
    return [line.strip() for line in out.splitlines() if line.strip()]


def virtual_audio_cable(endpoints: list[str] | None = None) -> str | None:
    """Return the name of an installed virtual audio cable, if any."""
    for name in endpoints if endpoints is not None else audio_endpoints():
        lowered = name.lower()
        if "cable" in lowered or "voicemeeter" in lowered or "virtual audio" in lowered:
            return name
    return None
