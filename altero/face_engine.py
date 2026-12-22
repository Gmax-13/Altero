"""Face engine: drives Deep-Live-Cam's swap pipeline without its UI.

The live loop mirrors Deep-Live-Cam's own ``_ProcessingWorker``
(face/modules/ui.py): periodic fast detection, swap, post-processing. Frames
go to Altero's preview and, optionally, to the OBS Virtual Camera so call and
streaming apps can pick them up as a webcam.
"""

from __future__ import annotations

import queue
import threading
import time
import traceback
from dataclasses import dataclass

import cv2
import numpy as np
from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QImage

from altero.config import FaceSettings, FileSettings

ENHANCER_KEYS = {
    "gfpgan": "face_enhancer",
    "gpen256": "face_enhancer_gpen256",
    "gpen512": "face_enhancer_gpen512",
}
ASYNC_SWAP_FACE_LOSS_GRACE_S = 0.5


@dataclass
class LiveStats:
    fps: float = 0.0
    width: int = 0
    height: int = 0
    camera_fps: float = 0.0
    face_found: bool = False
    virtual_camera: str = ""
    proc_ms: float = 0.0       # average processing time per frame (detect + swap + output)


def bgr_to_qimage(frame: np.ndarray) -> QImage:
    rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
    h, w, _ = rgb.shape
    return QImage(rgb.data, w, h, 3 * w, QImage.Format.Format_RGB888).copy()


class FaceEngine(QObject):
    """Owns the Deep-Live-Cam globals and the live capture/processing threads."""

    status = Signal(str)
    frame_ready = Signal(QImage)
    stats_changed = Signal(object)          # LiveStats
    live_changed = Signal(bool)
    ready_changed = Signal(bool)             # models loaded
    source_loaded = Signal(str, bool)        # path, face detected
    job_finished = Signal(bool, str)         # ok, output path or message

    def __init__(self, settings: FaceSettings, parent: QObject | None = None):
        super().__init__(parent)
        self.settings = settings
        self._modules_loaded = False
        self._ready = False
        self._stop = threading.Event()
        self._threads: list[threading.Thread] = []
        self._source_face = None
        self._source_lock = threading.Lock()
        self._live = False
        self._job_thread: threading.Thread | None = None

    # -- engine set-up ---------------------------------------------------

    def _load_modules(self) -> None:
        if self._modules_loaded:
            return
        import modules.globals as g
        import modules.core as core
        import modules.ui as dlc_ui

        # Deep-Live-Cam reports progress through modules.ui.update_status;
        # route it into Altero's status bar instead of its own window.
        dlc_ui.update_status = lambda text: self.status.emit(str(text))
        g.headless = False

        provider = self.settings.execution_provider
        providers = core.decode_execution_providers([provider])
        if not providers:
            providers = core.decode_execution_providers(["cpu"])
            self.status.emit(f"Execution provider '{provider}' is unavailable; using the CPU.")
        if "CPUExecutionProvider" not in providers:
            providers.append("CPUExecutionProvider")
        g.execution_providers = providers
        g.execution_threads = core.suggest_execution_threads()
        g.max_memory = core.suggest_max_memory()
        g.frame_processors = ["face_swapper"]
        g.keep_frames = False
        g.map_faces = False
        self._modules_loaded = True
        self.apply_settings()

    def apply_settings(self) -> None:
        """Push FaceSettings into Deep-Live-Cam's globals (safe while live)."""
        if not self._modules_loaded:
            return
        import modules.globals as g
        from modules.face_analyser import reset_face_analyser

        s = self.settings
        g.live_mirror = s.mirror
        g.many_faces = s.many_faces
        g.opacity = max(0, min(100, s.opacity)) / 100
        g.face_swapper_enabled = True
        g.sharpness = max(0, min(50, s.sharpness)) / 10
        g.forehead_height = (100 - max(0, min(100, s.forehead))) / 100
        g.mouth_mask_size = float(max(0, min(100, s.mouth_mask)))
        g.mouth_mask = s.mouth_mask > 0
        g.show_mouth_mask_box = False
        g.poisson_blend = s.poisson_blend
        g.color_correction = s.color_correction
        g.live_async_swap = s.async_swap
        g.show_fps = False  # Altero draws its own FPS readout
        g.capture_resolution = tuple(s.resolution)
        for key in ENHANCER_KEYS.values():
            g.fp_ui[key] = False
        if s.enhancer in ENHANCER_KEYS:
            g.fp_ui[ENHANCER_KEYS[s.enhancer]] = True
        if g.det_size != s.det_size and s.det_size in (160, 320, 640):
            g.det_size = s.det_size
            reset_face_analyser()

    def warm_up(self) -> None:
        """Load the detector and swap model in the background."""
        threading.Thread(target=self._warm_up, name="altero-face-warmup", daemon=True).start()

    def _warm_up(self) -> None:
        try:
            self.status.emit("Loading face models…")
            self._load_modules()
            from modules.face_analyser import get_face_analyser
            from modules.processors.frame import face_swapper

            if not face_swapper.pre_check():
                self.status.emit("Face swap model is missing and could not be downloaded.")
                return
            get_face_analyser()
            if face_swapper.get_face_swapper() is None:
                self.status.emit("Face swap model failed to load.")
                return
            self._ready = True
            self.ready_changed.emit(True)
            self.status.emit("Face engine ready.")
            if self.settings.source_path:
                self._load_source(self.settings.source_path)
        except Exception as exc:  # noqa: BLE001 - surface any start-up failure
            traceback.print_exc()
            self.status.emit(f"Face engine failed to start: {exc}")

    @property
    def ready(self) -> bool:
        return self._ready

    @property
    def live(self) -> bool:
        return self._live

    # -- source face -----------------------------------------------------

    def set_source(self, path: str) -> None:
        self.settings.source_path = path
        if self._ready:
            threading.Thread(target=self._load_source, args=(path,), daemon=True).start()

    def _load_source(self, path: str) -> None:
        from modules import imread_unicode
        from modules.face_analyser import get_one_face

        image = imread_unicode(path)
        face = get_one_face(image) if image is not None else None
        with self._source_lock:
            self._source_face = face
        import modules.globals as g

        g.source_path = path if face is not None else None
        if image is None:
            self.status.emit("Could not read the source image.")
        elif face is None:
            self.status.emit("No face found in the source image. Pick a clear, front-facing photo.")
        else:
            self.status.emit("Source face loaded.")
        self.source_loaded.emit(path, face is not None)

    # -- live ------------------------------------------------------------

    def start_live(self, camera_index: int) -> bool:
        if self._live:
            return True
        if not self._ready:
            self.status.emit("The face engine is still loading.")
            return False
        with self._source_lock:
            has_source = self._source_face is not None
        if not has_source:
            self.status.emit("Choose a source face first.")
            return False
        self.apply_settings()
        from modules.video_capture import VideoCapturer

        try:
            cap = VideoCapturer(camera_index)
        except ValueError as exc:
            self.status.emit(str(exc))
            return False
        w, h = self.settings.resolution
        if not cap.start(w, h, 60):
            self.status.emit("Could not open the camera. Close any other app that is using it.")
            return False

        self._stop.clear()
        capture_q: queue.Queue = queue.Queue(maxsize=2)
        self._threads = [
            threading.Thread(target=self._capture_loop, args=(cap, capture_q), name="altero-capture", daemon=True),
            threading.Thread(target=self._process_loop, args=(cap, capture_q), name="altero-process", daemon=True),
        ]
        for t in self._threads:
            t.start()
        self._live = True
        self.live_changed.emit(True)
        self.status.emit(f"Live: camera {cap.actual_width}x{cap.actual_height} at {cap.actual_fps:.0f} fps.")
        return True

    def stop_live(self) -> None:
        if not self._live:
            return
        self._stop.set()
        for t in self._threads:
            t.join(timeout=30)
        self._threads = []
        self._live = False
        self.live_changed.emit(False)
        self.status.emit("Face stopped.")

    def _capture_loop(self, cap, out_q: queue.Queue) -> None:
        try:
            while not self._stop.is_set():
                ok, frame = cap.read()
                if not ok:
                    self.status.emit("The camera stopped sending frames.")
                    self._stop.set()
                    break
                _put_latest(out_q, frame)
        finally:
            # Only the capture thread touches cap.read(), so release here.
            cap.release()

    def _process_loop(self, cap, in_q: queue.Queue) -> None:
        import modules.globals as g
        from modules.face_analyser import (
            detect_many_faces_fast,
            detect_one_face_fast,
            ensure_landmarks,
            masking_needs_landmarks,
        )
        from modules.processors.frame.core import get_frame_processors_modules

        camera_fps = max(cap.actual_fps or 30.0, 1.0)
        det_interval = max(1, round(camera_fps * 0.08))
        vcam = None
        vcam_size = None
        vcam_failed = False
        async_swapper = None
        face_lost_at = None
        cached_one = None
        cached_many = None
        det_count = 0
        frames = 0
        proc_total = 0.0
        fps = 0.0
        t_prev = time.time()
        stats = LiveStats(camera_fps=camera_fps)

        try:
            while not self._stop.is_set():
                try:
                    frame = in_q.get(timeout=0.05)
                except queue.Empty:
                    continue
                t_frame = time.perf_counter()

                processors = get_frame_processors_modules(g.frame_processors)
                with self._source_lock:
                    source_face = self._source_face
                if g.live_mirror:
                    frame = cv2.flip(frame, 1)

                det_count += 1
                if det_count % det_interval == 0:
                    if g.many_faces:
                        cached_one, cached_many = None, detect_many_faces_fast(frame)
                    else:
                        cached_one, cached_many = detect_one_face_fast(frame), None
                faces = cached_many or ([cached_one] if cached_one is not None else None)
                if faces and masking_needs_landmarks():
                    ensure_landmarks(frame, faces)

                if source_face is not None:
                    for fp in processors:
                        if fp.NAME == "DLC.FACE-SWAPPER":
                            bboxes = []
                            if g.many_faces and cached_many:
                                result = frame.copy()
                                for face in cached_many:
                                    result = fp.swap_face(source_face, face, result)
                                    if getattr(face, "bbox", None) is not None:
                                        bboxes.append(face.bbox.astype(int))
                                frame = result
                            elif cached_one is not None:
                                if g.live_async_swap:
                                    if async_swapper is None:
                                        async_swapper = fp.AsyncLiveSwapper()
                                    frame = async_swapper.swap(source_face, cached_one, frame)
                                else:
                                    frame = fp.swap_face(source_face, cached_one, frame)
                                if getattr(cached_one, "bbox", None) is not None:
                                    bboxes.append(cached_one.bbox.astype(int))
                            frame = fp.apply_post_processing(frame, bboxes)
                        else:
                            key = fp.NAME.split(".")[-1].lower().replace("-", "_")
                            if g.fp_ui.get(key, False):
                                frame = fp.process_frame(None, frame, detected_faces=faces)

                if cached_one is not None or cached_many:
                    face_lost_at = None
                elif face_lost_at is None:
                    face_lost_at = time.monotonic()
                if async_swapper is not None and (
                    not g.live_async_swap
                    or (face_lost_at is not None and time.monotonic() - face_lost_at > ASYNC_SWAP_FACE_LOSS_GRACE_S)
                ):
                    async_swapper.clear()

                # Virtual camera output (OBS Virtual Camera).
                if self.settings.virtual_camera and not vcam_failed:
                    h, w = frame.shape[:2]
                    if vcam is None or vcam_size != (w, h):
                        if vcam is not None:
                            vcam.close()
                        vcam, vcam_failed = _open_virtual_camera(w, h, camera_fps, self.status)
                        vcam_size = (w, h)
                        stats.virtual_camera = vcam.device if vcam is not None else ""
                    if vcam is not None:
                        vcam.send(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
                elif not self.settings.virtual_camera and vcam is not None:
                    vcam.close()
                    vcam = None
                    stats.virtual_camera = ""

                frames += 1
                proc_total += time.perf_counter() - t_frame
                now = time.time()
                if now - t_prev >= 0.5:
                    fps = frames / (now - t_prev)
                    stats.proc_ms = 1000 * proc_total / max(frames, 1)
                    frames, t_prev, proc_total = 0, now, 0.0
                    stats.fps = fps
                    stats.height, stats.width = frame.shape[:2]
                    stats.face_found = cached_one is not None or bool(cached_many)
                    self.stats_changed.emit(stats)
                self.frame_ready.emit(bgr_to_qimage(frame))
        except Exception as exc:  # noqa: BLE001 - keep the app alive, report it
            traceback.print_exc()
            self.status.emit(f"Live face processing stopped: {exc}")
            self._stop.set()
        finally:
            if async_swapper is not None:
                async_swapper.close()
            if vcam is not None:
                vcam.close()

    # -- image / video files --------------------------------------------

    def process_file(self, source: str, target: str, output: str, files: FileSettings) -> None:
        """Swap the source face into an image or video file (background thread)."""
        if self._job_thread is not None and self._job_thread.is_alive():
            self.status.emit("A file is already being processed.")
            return
        self._job_thread = threading.Thread(
            target=self._run_job, args=(source, target, output, files), name="altero-file-job", daemon=True
        )
        self._job_thread.start()

    def _run_job(self, source: str, target: str, output: str, files: FileSettings) -> None:
        import os

        try:
            self._load_modules()
            import modules.core as core
            import modules.globals as g

            if not core.pre_check():
                self.job_finished.emit(False, "ffmpeg was not found on PATH.")
                return
            self.apply_settings()
            g.source_path, g.target_path, g.output_path = source, target, output
            g.nsfw_filter = files.nsfw_filter
            g.keep_fps, g.keep_audio = files.keep_fps, files.keep_audio
            g.video_encoder, g.video_quality = files.video_encoder, files.video_quality
            core.start()
            ok = os.path.isfile(output) and os.path.getsize(output) > 0
            self.job_finished.emit(ok, output if ok else "Processing did not produce an output file.")
        except Exception as exc:  # noqa: BLE001
            traceback.print_exc()
            self.job_finished.emit(False, f"Processing failed: {exc}")
        finally:
            if self.settings.source_path:
                import modules.globals as g

                g.source_path = self.settings.source_path

    def shutdown(self) -> None:
        self.stop_live()


def _put_latest(q: queue.Queue, item) -> None:
    try:
        q.put_nowait(item)
    except queue.Full:
        try:
            q.get_nowait()
        except queue.Empty:
            pass
        try:
            q.put_nowait(item)
        except queue.Full:
            pass


def _open_virtual_camera(width: int, height: int, fps: float, status: Signal):
    try:
        import pyvirtualcam

        cam = pyvirtualcam.Camera(width=width, height=height, fps=min(60.0, max(fps, 15.0)), backend="obs")
        status.emit(f"Sending video to {cam.device}.")
        return cam, False
    except Exception as exc:  # noqa: BLE001 - OBS missing or camera busy
        status.emit(
            f"Virtual camera unavailable ({exc}). Install OBS Studio, and close OBS's own "
            "virtual camera if it is running."
        )
        return None, True
