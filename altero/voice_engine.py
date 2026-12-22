"""Voice engine: runs VCClient's vcclient-server hidden and drives its REST API.

API reference: VCClient v3 ``src/apps/vcclient-server/docs/api.md``. The
server captures the microphone and plays converted audio on local WASAPI
devices itself; Altero only sends commands and reads status.
"""

from __future__ import annotations

import ctypes
import secrets
import socket
import subprocess
import sys
import threading
import time
import traceback
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Callable

import requests
from PySide6.QtCore import QObject, Signal

from altero.config import VoiceSettings
from altero.dxgi import Adapter, hardware_adapters, preferred_voice_adapter
from altero.paths import LOG_DIR, VOICE_SERVER_EXE, user_data_dir

CREATE_NO_WINDOW = 0x08000000


class VoiceApiError(RuntimeError):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status, self.code = status, code


class VoiceClient:
    """Thin wrapper over the VCClient v1 REST API."""

    def __init__(self, base_url: str, token: str):
        self.base = base_url.rstrip("/") + "/api/v1"
        self.session = requests.Session()
        self.session.trust_env = False  # never send loopback calls through a proxy
        self.session.headers["Authorization"] = f"Bearer {token}"

    def _call(self, method: str, path: str, timeout: float = 10, **kwargs) -> Any:
        resp = self.session.request(method, self.base + path, timeout=timeout, **kwargs)
        if resp.status_code >= 400:
            try:
                err = resp.json()["error"]
                raise VoiceApiError(resp.status_code, err.get("code", ""), err.get("message", resp.text))
            except (ValueError, KeyError, TypeError):
                raise VoiceApiError(resp.status_code, "http", resp.text[:300]) from None
        if not resp.content:
            return None
        return resp.json()

    # info / status
    def info(self) -> dict: return self._call("GET", "/info", timeout=2)
    def status(self) -> dict: return self._call("GET", "/status", timeout=3)
    def storage(self) -> dict: return self._call("GET", "/storage")
    def logs(self, lines: int = 50, level: str = "warn") -> dict:
        return self._call("GET", "/logs", params={"lines": lines, "level": level})

    # shared models
    def shared_models(self) -> dict: return self._call("GET", "/shared-models")
    def download_shared_models(self) -> dict: return self._call("POST", "/shared-models/download")

    # devices / route
    def devices(self) -> dict: return self._call("GET", "/audio/devices")
    def route(self) -> dict: return self._call("GET", "/route")
    def set_route(self, **route) -> dict: return self._call("PUT", "/route", json=route)

    # conversion
    def start(self, wait_ms: int = 120_000) -> dict:
        return self._call("POST", "/start", params={"wait_ms": wait_ms}, timeout=wait_ms / 1000 + 10)
    def stop(self, wait_ms: int = 10_000) -> dict:
        return self._call("POST", "/stop", params={"wait_ms": wait_ms}, timeout=wait_ms / 1000 + 10)

    # models
    def models(self) -> dict: return self._call("GET", "/models")
    def upload_model(self, path: Path, name: str) -> dict:
        with open(path, "rb") as fh:
            return self._call(
                "POST", "/models/upload", params={"name": name}, data=fh,
                headers={"Content-Type": "application/octet-stream"}, timeout=600,
            )
    def upload_index(self, model_id: str, path: Path) -> dict:
        with open(path, "rb") as fh:
            return self._call(
                "PUT", f"/models/{model_id}/index", data=fh,
                headers={"Content-Type": "application/octet-stream"}, timeout=1200,
            )
    def select_model(self, model_id: str, wait_ms: int = 60_000) -> dict:
        return self._call("POST", f"/models/{model_id}/select", params={"wait_ms": wait_ms}, timeout=wait_ms / 1000 + 10)
    def delete_model(self, model_id: str) -> dict: return self._call("DELETE", f"/models/{model_id}")

    # samples
    def samples(self) -> dict: return self._call("GET", "/samples")
    def download_sample(self, sample_id: str) -> dict: return self._call("POST", f"/samples/{sample_id}/download")

    # settings
    def settings(self) -> dict: return self._call("GET", "/settings")
    def patch_settings(self, values: dict, wait_ms: int | None = None) -> dict:
        params = {"wait_ms": wait_ms} if wait_ms else None
        timeout = (wait_ms or 0) / 1000 + 10
        return self._call("PATCH", "/settings", json=values, params=params, timeout=timeout)


class _JobObject:
    """Windows job object that kills the server if Altero exits or crashes."""

    def __init__(self):
        self.handle = None
        if sys.platform != "win32":
            return
        k32 = ctypes.windll.kernel32
        k32.CreateJobObjectW.restype = ctypes.c_void_p
        handle = k32.CreateJobObjectW(None, None)
        if not handle:
            return

        class _BASIC(ctypes.Structure):
            _fields_ = [
                ("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
                ("LimitFlags", ctypes.c_uint32), ("MinimumWorkingSetSize", ctypes.c_size_t),
                ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", ctypes.c_uint32),
                ("Affinity", ctypes.c_size_t), ("PriorityClass", ctypes.c_uint32), ("SchedulingClass", ctypes.c_uint32),
            ]

        class _IO(ctypes.Structure):
            _fields_ = [(n, ctypes.c_uint64) for n in (
                "ReadOperationCount", "WriteOperationCount", "OtherOperationCount",
                "ReadTransferCount", "WriteTransferCount", "OtherTransferCount")]

        class _EXTENDED(ctypes.Structure):
            _fields_ = [
                ("BasicLimitInformation", _BASIC), ("IoInfo", _IO),
                ("ProcessMemoryLimit", ctypes.c_size_t), ("JobMemoryLimit", ctypes.c_size_t),
                ("PeakProcessMemoryUsed", ctypes.c_size_t), ("PeakJobMemoryUsed", ctypes.c_size_t),
            ]

        info = _EXTENDED()
        info.BasicLimitInformation.LimitFlags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        k32.SetInformationJobObject.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_uint32]
        if k32.SetInformationJobObject(handle, 9, ctypes.byref(info), ctypes.sizeof(info)):
            self.handle = handle

    def assign(self, proc: subprocess.Popen) -> None:
        if self.handle is None:
            return
        k32 = ctypes.windll.kernel32
        k32.AssignProcessToJobObject.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        k32.AssignProcessToJobObject(self.handle, ctypes.c_void_p(int(proc._handle)))  # noqa: SLF001


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class VoiceEngine(QObject):
    """Starts the VCClient server and exposes its state through Qt signals."""

    status = Signal(str)
    server_ready = Signal(bool)
    state_changed = Signal(dict)        # full /status payload, ~4x per second
    models_changed = Signal(list, object)  # models, selected id
    devices_changed = Signal(list)
    settings_changed = Signal(dict)     # GET /settings payload
    samples_changed = Signal(list)
    live_changed = Signal(bool)

    def __init__(self, settings: VoiceSettings, parent: QObject | None = None):
        super().__init__(parent)
        self.settings = settings
        self.client: VoiceClient | None = None
        self.adapters: list[Adapter] = []
        self.info: dict = {}
        self._proc: subprocess.Popen | None = None
        self._job = _JobObject()
        self._pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="altero-voice")
        self._poll_stop = threading.Event()
        self._models_rev = None
        self._running = False
        self._log_file = None

    # -- server process --------------------------------------------------

    @staticmethod
    def installed() -> bool:
        return VOICE_SERVER_EXE.is_file()

    def start_server(self) -> None:
        self._pool.submit(self._start_server)

    def _start_server(self) -> None:
        if not self.installed():
            self.status.emit("Voice engine not installed. Run setup.ps1 to download VCClient.")
            self.server_ready.emit(False)
            return
        try:
            port, token = _free_port(), secrets.token_urlsafe(24)
            data_dir = user_data_dir() / "voice"
            data_dir.mkdir(parents=True, exist_ok=True)
            args = [
                str(VOICE_SERVER_EXE), "--port", str(port), "--token", token,
                "--data-dir", str(data_dir), "--log-level", "info",
            ]
            self._log_file = open(LOG_DIR / "voice-server.log", "a", encoding="utf-8", errors="replace")
            self._proc = subprocess.Popen(
                args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL,
                creationflags=CREATE_NO_WINDOW if sys.platform == "win32" else 0,
                cwd=str(VOICE_SERVER_EXE.parent),
            )
            self._job.assign(self._proc)
            for pipe in (self._proc.stdout, self._proc.stderr):
                threading.Thread(target=self._drain, args=(pipe,), daemon=True).start()

            self.client = VoiceClient(f"http://127.0.0.1:{port}", token)
            deadline = time.monotonic() + 30
            while True:
                if self._proc.poll() is not None:
                    raise RuntimeError(f"vcclient-server exited with code {self._proc.returncode}; see {LOG_DIR / 'voice-server.log'}")
                try:
                    self.info = self.client.info()
                    break
                except requests.RequestException:
                    if time.monotonic() > deadline:
                        raise RuntimeError("vcclient-server did not respond within 30 s") from None
                    time.sleep(0.25)

            self._configure_backend()
            self._ensure_shared_models()
            self.refresh_all()
            self._poll_stop.clear()
            threading.Thread(target=self._poll, name="altero-voice-poll", daemon=True).start()
            self.status.emit(f"Voice engine ready (VCClient {self.info.get('version', '?')}).")
            self.server_ready.emit(True)
        except Exception as exc:  # noqa: BLE001
            traceback.print_exc()
            self.status.emit(f"Voice engine failed to start: {exc}")
            self.server_ready.emit(False)

    def _drain(self, pipe) -> None:
        for raw in iter(pipe.readline, b""):
            line = raw.decode("utf-8", errors="replace").rstrip()
            if self._log_file and line:
                try:
                    self._log_file.write(line + "\n")
                    self._log_file.flush()
                except (OSError, ValueError):
                    pass

    def _configure_backend(self) -> None:
        """Use DirectML on a GPU other than the one the face engine uses."""
        assert self.client is not None
        backends = {b["name"]: b for b in self.info.get("backends", [])}
        patch: dict[str, Any] = {}
        if backends.get("directml", {}).get("available"):
            self.adapters = hardware_adapters()
            adapter = preferred_voice_adapter(self.adapters, self.settings.gpu_adapter_name)
            patch["backend"] = "directml"
            patch["gpu_device"] = adapter.index if adapter else None
        else:
            patch["backend"] = "cpu"
        current = self.client.settings()["settings"]["global"]
        if any(current.get(k) != v for k, v in patch.items()):
            self.client.patch_settings({"global": patch})

    def _ensure_shared_models(self) -> None:
        assert self.client is not None
        status = self.client.shared_models()["shared_models"]["status"]
        if any(status.get(k, {}).get("state") in ("missing", "error") for k in ("hubert", "rmvpe")):
            self.status.emit("Downloading voice base models (HuBERT + RMVPE, about 360 MB)…")
            self.client.download_shared_models()

    def set_gpu_adapter(self, adapter: Adapter | None) -> None:
        """Choose the DirectML GPU for voice; None means Altero's automatic pick."""
        self.settings.gpu_adapter_name = adapter.name if adapter else ""
        target = adapter or preferred_voice_adapter(self.adapters)
        index = target.index if target else None
        self.run(lambda c: c.patch_settings({"global": {"backend": "directml", "gpu_device": index}}),
                 done=lambda _r: (self.refresh_settings(),
                                  self.status.emit(f"Voice GPU: {target.name if target else 'default'} (applies when the engine rebuilds).")),
                 error_prefix="Voice GPU")

    # -- polling -------------------------------------------------------------

    def _poll(self) -> None:
        while not self._poll_stop.is_set():
            try:
                st = self.client.status() if self.client else None
            except requests.RequestException:
                st = None
            except VoiceApiError:
                st = None
            if st is not None:
                running = st.get("state") in ("loading", "running")
                if running != self._running:
                    self._running = running
                    self.live_changed.emit(running)
                if st.get("models_rev") != self._models_rev:
                    self._models_rev = st.get("models_rev")
                    self.refresh_models()
                self.state_changed.emit(st)
            elif self._proc is not None and self._proc.poll() is not None:
                self.status.emit("The voice engine stopped unexpectedly.")
                self.server_ready.emit(False)
                return
            self._poll_stop.wait(0.25)

    # -- async helpers ---------------------------------------------------

    def run(self, call: Callable[[VoiceClient], Any], done: Callable[[Any], None] | None = None,
            error_prefix: str = "Voice") -> None:
        """Run an API call off the UI thread; report errors on the status bar."""
        def task():
            if self.client is None:
                self.status.emit("The voice engine is not running.")
                return
            try:
                result = call(self.client)
                if done:
                    done(result)
            except VoiceApiError as exc:
                self.status.emit(f"{error_prefix}: {exc}")
            except requests.RequestException as exc:
                self.status.emit(f"{error_prefix}: could not reach the voice engine ({exc.__class__.__name__}).")
        self._pool.submit(task)

    def refresh_all(self) -> None:
        self.refresh_models()
        self.refresh_devices()
        self.refresh_settings()
        self.refresh_samples()

    def refresh_models(self) -> None:
        self.run(lambda c: c.models(), lambda r: self.models_changed.emit(r.get("models", []), r.get("selected")))

    def refresh_devices(self) -> None:
        self.run(lambda c: c.devices(), lambda r: self.devices_changed.emit(r.get("devices", [])))

    def refresh_settings(self) -> None:
        self.run(lambda c: c.settings(), lambda r: self.settings_changed.emit(r.get("settings", {})))

    def refresh_samples(self) -> None:
        self.run(lambda c: c.samples(), lambda r: self.samples_changed.emit(r.get("samples", [])))

    # -- actions ---------------------------------------------------------

    def start_live(self) -> None:
        def go(c: VoiceClient):
            route = c.route()["route"]
            if route.get("input") != "mic" or route.get("output") != "speaker":
                c.set_route(input="mic", output="speaker")
            return c.start()
        def done(r):
            st = r.get("status", {})
            if st.get("state") == "error":
                err = st.get("device_error") or {}
                self.status.emit(f"Voice could not start: {err.get('message') or st.get('last_error') or 'unknown error'}")
            else:
                self.status.emit("Voice live.")
        self.status.emit("Starting voice conversion…")
        self.run(go, done, "Voice could not start")

    def stop_live(self) -> None:
        self.run(lambda c: c.stop(), lambda _r: self.status.emit("Voice stopped."))

    def set_devices(self, input_device: str | None, output_device: str | None, monitor_device: str | None) -> None:
        self.run(lambda c: c.set_route(input="mic", output="speaker", input_device=input_device,
                                       output_device=output_device, monitor_device=monitor_device),
                 lambda _r: self.status.emit("Audio devices updated."), "Audio devices")

    def select_model(self, model_id: str) -> None:
        self.status.emit("Loading voice model…")
        self.run(lambda c: c.select_model(model_id), lambda _r: (self.refresh_settings(), self.status.emit("Voice model selected.")), "Voice model")

    def upload_model(self, pth: Path, name: str, index: Path | None = None) -> None:
        def go(c: VoiceClient):
            model = c.upload_model(pth, name)["model"]
            if index is not None:
                self.status.emit("Uploading index file…")
                c.upload_index(model["id"], index)
            return model
        self.status.emit(f"Adding voice model {name}…")
        self.run(go, lambda m: (self.status.emit(f"Added voice model {m.get('name')}."), self.refresh_models()), "Add voice model")

    def delete_model(self, model_id: str) -> None:
        self.run(lambda c: c.delete_model(model_id), lambda _r: self.refresh_models(), "Delete voice model")

    def download_sample(self, sample_id: str) -> None:
        self.run(lambda c: c.download_sample(sample_id), lambda _r: self.status.emit("Downloading sample voice…"), "Sample voice")

    def patch(self, values: dict) -> None:
        """PATCH /settings with flat keys; refreshes settings afterwards."""
        self.run(lambda c: c.patch_settings(values), lambda r: self.settings_changed.emit(r.get("settings", {})), "Voice setting")

    # -- shutdown ---------------------------------------------------------

    def shutdown(self) -> None:
        self._poll_stop.set()
        proc = self._proc
        if proc is None:
            return
        if self.client is not None and proc.poll() is None:
            try:
                self.client.stop(wait_ms=3000)
            except Exception:  # noqa: BLE001
                pass
            try:
                self.client.storage()  # flushes pending settings to disk
                time.sleep(0.5)
            except Exception:  # noqa: BLE001
                pass
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
        self._proc = None
        if self._log_file:
            self._log_file.close()
            self._log_file = None
        self._pool.shutdown(wait=False, cancel_futures=True)
