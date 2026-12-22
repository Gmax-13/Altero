"""Process setup that has to run before the face engine imports onnxruntime.

Adapted from Deep-Live-Cam's run.py: puts face/ on sys.path so its
``modules`` package imports unchanged, and registers the CUDA/cuDNN DLL
folders that ship inside the PyTorch wheel so onnxruntime-gpu can load them.
"""

from __future__ import annotations

import os
import sys

from altero.paths import FACE_DIR

_DLL_HANDLES: list = []


def _register_cuda_dlls() -> None:
    site_packages = os.path.join(sys.prefix, "Lib", "site-packages")
    torch_lib = os.path.join(site_packages, "torch", "lib")
    candidates = [torch_lib]
    if os.path.isfile(os.path.join(torch_lib, "cudart64_13.dll")):
        toolkit = os.environ.get("CUDA_PATH_V13_2")
        if toolkit and os.path.isdir(toolkit):
            os.environ["CUDA_PATH"] = os.environ["CUDA_HOME"] = toolkit
            candidates += [os.path.join(toolkit, "bin"), os.path.join(toolkit, "bin", "x64")]
    else:
        nvidia_dir = os.path.join(site_packages, "nvidia")
        if os.path.isdir(nvidia_dir):
            for pkg in os.listdir(nvidia_dir):
                bin_dir = os.path.join(nvidia_dir, pkg, "bin")
                if os.path.isdir(bin_dir):
                    candidates.append(bin_dir)
    for directory in reversed(candidates):
        if os.path.isdir(directory):
            os.environ["PATH"] = directory + os.pathsep + os.environ["PATH"]
            try:
                _DLL_HANDLES.append(os.add_dll_directory(directory))
            except OSError:
                pass


def _find_ffmpeg() -> None:
    """Add a winget-installed ffmpeg to PATH when the inherited PATH predates it."""
    import shutil

    if shutil.which("ffmpeg") and shutil.which("ffprobe"):
        return
    packages = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Microsoft", "WinGet", "Packages")
    if not os.path.isdir(packages):
        return
    for entry in os.listdir(packages):
        if not entry.lower().startswith("gyan.ffmpeg"):
            continue
        root = os.path.join(packages, entry)
        for sub in os.listdir(root):
            bin_dir = os.path.join(root, sub, "bin")
            if os.path.isfile(os.path.join(bin_dir, "ffmpeg.exe")):
                os.environ["PATH"] = os.environ["PATH"] + os.pathsep + bin_dir
                return


def prepare() -> None:
    face = str(FACE_DIR)
    if face not in sys.path:
        sys.path.insert(0, face)
    # Deep-Live-Cam looks for a bundled ffmpeg next to its own root.
    os.environ["PATH"] = face + os.pathsep + os.environ.get("PATH", "")
    if sys.platform == "win32":
        _find_ffmpeg()
    # Same thread settings Deep-Live-Cam uses for its CUDA runs.
    os.environ.setdefault("OMP_NUM_THREADS", "6")
    os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "2")
    if sys.platform == "win32":
        _register_cuda_dlls()
