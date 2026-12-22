"""Studio: the dashboard. Live preview, face + voice at a glance, Go Live."""

from __future__ import annotations

import threading

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QImage
from PySide6.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from altero import devices
from altero.face_engine import LiveStats
from altero.ui.context import AppContext
from altero.ui.widgets import (
    Card,
    LabeledSlider,
    LevelMeter,
    NoWheelCombo,
    PreviewView,
    StatusChip,
    Toggle,
    page_header,
    rounded_thumbnail,
)

IMAGE_FILTER = "Images (*.png *.jpg *.jpeg *.bmp *.webp)"


class StudioPage(QWidget):
    _system_checked = Signal(dict)

    def __init__(self, ctx: AppContext):
        super().__init__()
        self._system_checked.connect(self._show_system)
        self.setObjectName("page")
        self.ctx = ctx
        self._voice_running = False
        self._voice_ready = False
        self._models: list[dict] = []
        self._selected_model = None
        self._stats = LiveStats()

        outer = QHBoxLayout(self)
        outer.setContentsMargins(24, 20, 24, 20)
        outer.setSpacing(18)

        # ---- left: header + preview -----------------------------------
        left = QVBoxLayout()
        left.setSpacing(12)
        left.addWidget(page_header("STUDIO", "Your swapped camera and converted voice, live."))
        self.preview = PreviewView("Preview appears here when you go live")
        left.addWidget(self.preview, 1)
        self.stats_line = QLabel("")
        self.stats_line.setObjectName("stat")
        left.addWidget(self.stats_line)
        outer.addLayout(left, 1)

        # ---- right: controls ------------------------------------------
        panel = QWidget()
        col = QVBoxLayout(panel)
        col.setContentsMargins(0, 0, 4, 0)
        col.setSpacing(12)

        # Face card
        face = Card("FACE")
        row = QHBoxLayout()
        self.thumb = QLabel()
        self.thumb.setFixedSize(84, 84)
        self.thumb.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.thumb.setStyleSheet("border:1px dashed #2e1d4d; border-radius:12px; color:#8d7fb3;")
        self.thumb.setText("no face")
        info = QVBoxLayout()
        self.face_state = QLabel("Choose the face to wear.")
        self.face_state.setObjectName("muted")
        self.face_state.setWordWrap(True)
        choose = QPushButton("Choose face…")
        choose.clicked.connect(self._choose_face)
        info.addWidget(self.face_state)
        info.addWidget(choose)
        row.addWidget(self.thumb)
        row.addLayout(info, 1)
        face.body.addLayout(row)
        self.camera = NoWheelCombo()
        self.camera.currentIndexChanged.connect(self._on_camera)
        face.body.addWidget(self.camera)
        self.face_toggle = Toggle("Face swap", True, "Include the face swap when you go live")
        self.face_toggle.toggled.connect(self._on_face_toggle)
        self.vcam_toggle = Toggle("Send to virtual camera", ctx.settings.face.virtual_camera,
                                  "Output to 'OBS Virtual Camera' so call and streaming apps can use it")
        self.vcam_toggle.toggled.connect(self._on_vcam_toggle)
        face.body.addWidget(self.face_toggle)
        face.body.addWidget(self.vcam_toggle)
        col.addWidget(face)

        # Voice card
        voice = Card("VOICE")
        self.voice_model = NoWheelCombo()
        self.voice_model.setPlaceholderText("No voice model yet")
        self.voice_model.activated.connect(self._on_model_picked)
        voice.body.addWidget(self.voice_model)
        self.pitch = LabeledSlider("Pitch", -24, 24, 0, 1, lambda v: f"{v:+.0f} st",
                                   "Shift the converted voice up or down in semitones")
        self.pitch.valueCommitted.connect(lambda v: ctx.voice.patch({"pitch_shift": int(v)}))
        self.pitch.setEnabled(False)
        voice.body.addWidget(self.pitch)
        for label_text, attr in (("IN", "meter_in"), ("OUT", "meter_out")):
            r = QHBoxLayout()
            lbl = QLabel(label_text)
            lbl.setObjectName("muted")
            lbl.setFixedWidth(30)
            meter = LevelMeter()
            setattr(self, attr, meter)
            r.addWidget(lbl)
            r.addWidget(meter, 1)
            voice.body.addLayout(r)
        self.voice_state = QLabel("Voice engine starting…")
        self.voice_state.setObjectName("muted")
        self.voice_state.setWordWrap(True)
        voice.body.addWidget(self.voice_state)
        self.voice_toggle = Toggle("Voice changer", ctx.include_voice, "Include voice conversion when you go live")
        self.voice_toggle.toggled.connect(self._on_voice_toggle)
        voice.body.addWidget(self.voice_toggle)
        col.addWidget(voice)

        # Go live
        self.go = QPushButton("GO LIVE")
        self.go.setObjectName("goLive")
        self.go.setCursor(Qt.CursorShape.PointingHandCursor)
        self.go.clicked.connect(self._toggle_live)
        col.addWidget(self.go)

        # System card
        system = Card("SYSTEM")
        self.chip_gpu = StatusChip("GPU: checking…")
        self.chip_face = StatusChip("Face engine: loading…", "busy")
        self.chip_voice = StatusChip("Voice engine: starting…", "busy")
        self.chip_vcam = StatusChip("Virtual camera: checking…")
        self.chip_cable = StatusChip("Audio cable: checking…")
        for chip in (self.chip_gpu, self.chip_face, self.chip_voice, self.chip_vcam, self.chip_cable):
            system.body.addWidget(chip)
        col.addWidget(system)
        col.addStretch(1)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setWidget(panel)
        scroll.setFixedWidth(360)
        outer.addWidget(scroll)

        # ---- wiring ----------------------------------------------------
        ctx.face.frame_ready.connect(self._on_frame)
        ctx.face.stats_changed.connect(self._on_stats)
        ctx.face.live_changed.connect(self._on_face_live)
        ctx.face.ready_changed.connect(self._on_face_ready)
        ctx.face.source_loaded.connect(self._on_source_loaded)
        ctx.voice.server_ready.connect(self._on_voice_ready)
        ctx.voice.models_changed.connect(self._on_models)
        ctx.voice.state_changed.connect(self._on_voice_state)
        ctx.voice.settings_changed.connect(self._on_voice_settings)
        ctx.changed.connect(self._on_ctx_changed)

        self._refresh_cameras()
        if ctx.settings.face.source_path:
            self._show_thumb(ctx.settings.face.source_path)
        QTimer.singleShot(200, self._refresh_system)

    # ---- face ------------------------------------------------------------

    def _refresh_cameras(self) -> None:
        self.ctx.cameras = devices.list_cameras()
        self.camera.blockSignals(True)
        self.camera.clear()
        # Don't offer our own output as an input.
        for i, name in enumerate(self.ctx.cameras):
            if name != "OBS Virtual Camera":
                self.camera.addItem(name, i)
        idx = self.camera.findData(self.ctx.settings.face.camera_index)
        self.camera.setCurrentIndex(idx if idx >= 0 else 0)
        self.camera.blockSignals(False)
        if self.camera.count() == 0:
            self.camera.addItem("No camera found", -1)
        elif idx < 0:
            self.ctx.settings.face.camera_index = self.camera.currentData()

    def _on_camera(self, _i: int) -> None:
        data = self.camera.currentData()
        if data is not None and data >= 0:
            self.ctx.settings.face.camera_index = data
            self.ctx.notify("camera")

    def _choose_face(self) -> None:
        start = self.ctx.settings.face.source_path or ""
        path, _f = QFileDialog.getOpenFileName(self, "Choose a face", start, IMAGE_FILTER)
        if path:
            self._show_thumb(path)
            self.face_state.setText("Analysing face…")
            self.ctx.face.set_source(path)
            self.ctx.notify("source")

    def _show_thumb(self, path: str) -> None:
        pix = rounded_thumbnail(path, 84)
        if pix is not None:
            self.thumb.setPixmap(pix)
            self.thumb.setStyleSheet("border:none;")

    def _on_source_loaded(self, path: str, ok: bool) -> None:
        self._show_thumb(path)
        self.face_state.setText("Face ready." if ok else "No face found in this photo.")

    def _on_face_ready(self, ok: bool) -> None:
        self.chip_face.set_state("ok" if ok else "warn", "Face engine: ready" if ok else "Face engine: not ready")

    def _on_face_toggle(self, on: bool) -> None:
        self.ctx.include_face = on

    def _on_vcam_toggle(self, on: bool) -> None:
        self.ctx.settings.face.virtual_camera = on
        self.ctx.notify("vcam")

    def _on_frame(self, image: QImage) -> None:
        self.preview.set_image(image)

    def _on_stats(self, stats: LiveStats) -> None:
        self._stats = stats
        self._update_overlay()

    def _on_face_live(self, live: bool) -> None:
        if not live:
            self.preview.set_image(None)
        self._update_live_button()
        self._update_overlay()

    # ---- voice -----------------------------------------------------------

    def _on_voice_ready(self, ok: bool) -> None:
        self._voice_ready = ok
        if ok:
            self.chip_voice.set_state("ok", "Voice engine: ready")
            self.voice_state.setText("Pick a voice model, or add one on the Voice page.")
        else:
            installed = self.ctx.voice.installed()
            self.chip_voice.set_state("warn", "Voice engine: not running" if installed else "Voice engine: not installed")
            self.voice_state.setText("Voice engine unavailable. See the System page.")

    def _on_models(self, models: list, selected) -> None:
        self._models, self._selected_model = models, selected
        self.voice_model.blockSignals(True)
        self.voice_model.clear()
        for m in models:
            self.voice_model.addItem(m.get("name") or m["id"], m["id"])
        idx = self.voice_model.findData(selected)
        self.voice_model.setCurrentIndex(idx)
        self.voice_model.blockSignals(False)
        self.pitch.setEnabled(selected is not None)

    def _on_model_picked(self, index: int) -> None:
        model_id = self.voice_model.itemData(index)
        if model_id and model_id != self._selected_model:
            self.ctx.voice.select_model(model_id)

    def _on_voice_settings(self, settings: dict) -> None:
        model = settings.get("model") or {}
        if "pitch_shift" in model:
            self.pitch.set_value_silently(model["pitch_shift"])
        self.pitch.setEnabled(settings.get("model_id") is not None)

    def _on_voice_state(self, st: dict) -> None:
        state = st.get("state")
        running = state in ("loading", "running")
        if running != self._voice_running:
            self._voice_running = running
            self._update_live_button()
        self.meter_in.set_db(st.get("input_level_db") if running else None)
        self.meter_out.set_db(st.get("output_level_db") if running else None)
        shared = st.get("shared_models") or {}
        pending = [k for k in ("hubert", "rmvpe") if (shared.get(k) or {}).get("state") not in (None, "ready")]
        if state == "running":
            self.voice_state.setText(f"Live · latency ≈ {_latency_ms(st):.0f} ms")
        elif state == "loading":
            self.voice_state.setText("Building voice engine…")
        elif state == "error":
            err = st.get("device_error") or {}
            self.voice_state.setText(f"Error: {err.get('message') or st.get('last_error') or 'unknown'}")
        elif pending:
            done = sum((shared.get(k) or {}).get("bytes", 0) for k in pending)
            total = sum((shared.get(k) or {}).get("total", 0) for k in pending) or 1
            self.voice_state.setText(f"Downloading base models… {100 * done / total:.0f}%")
        elif self._selected_model is None:
            self.voice_state.setText("Pick a voice model, or add one on the Voice page.")
        else:
            self.voice_state.setText("Ready.")
        self._update_overlay()

    def _on_voice_toggle(self, on: bool) -> None:
        self.ctx.include_voice = on
        self.ctx.settings.voice.enabled = on
        self.ctx.notify("voice_toggle")

    # ---- go live ---------------------------------------------------------

    def _any_live(self) -> bool:
        return self.ctx.face.live or self._voice_running

    def _toggle_live(self) -> None:
        if self._any_live():
            if self.ctx.face.live:
                self.ctx.face.stop_live()
            if self._voice_running:
                self.ctx.voice.stop_live()
            return
        started = False
        if self.ctx.include_face:
            started |= self.ctx.face.start_live(self.ctx.settings.face.camera_index)
        if self.ctx.include_voice:
            if not self._voice_ready:
                self.ctx.status.emit("The voice engine isn't running. See the System page.")
            elif self._selected_model is None:
                self.ctx.status.emit("Pick a voice model first.")
            else:
                self.ctx.voice.start_live()
                started = True
        if not (self.ctx.include_face or self.ctx.include_voice):
            self.ctx.status.emit("Turn on Face swap or Voice changer first.")

    def _update_live_button(self) -> None:
        live = self._any_live()
        self.go.setText("STOP" if live else "GO LIVE")
        self.go.setProperty("live", "true" if live else "false")
        self.go.style().unpolish(self.go)
        self.go.style().polish(self.go)

    def _update_overlay(self) -> None:
        parts = []
        if self.ctx.face.live:
            s = self._stats
            parts.append(f"FACE {s.fps:4.1f} FPS · {s.proc_ms:.0f} ms")
            if s.width:
                parts.append(f"{s.width}×{s.height}")
            parts.append("FACE LOCKED" if s.face_found else "NO FACE")
        if self._voice_running:
            parts.append("VOICE ON")
        live = bool(parts)
        self.preview.set_overlay("LIVE · " + " · ".join(parts) if live else "", live)
        if self.ctx.face.live:
            s = self._stats
            capacity = 1000 / s.proc_ms if s.proc_ms else 0
            line = f"camera {s.camera_fps:.0f} fps · processing {s.proc_ms:.0f} ms/frame (up to {capacity:.0f} fps)"
            if s.camera_fps and capacity > s.camera_fps * 1.3:
                line += " · the camera is the limit: add light"
            if s.virtual_camera:
                line += f" · → {s.virtual_camera}"
            self.stats_line.setText(line)
        else:
            self.stats_line.setText("")

    # ---- system ----------------------------------------------------------

    def _refresh_system(self) -> None:
        def work():
            gpu = devices.nvidia_gpu()
            self._system_checked.emit({
                "gpu": gpu, "obs": devices.obs_virtual_camera_installed(), "cable": devices.virtual_audio_cable(),
            })
        threading.Thread(target=work, daemon=True).start()

    def _show_system(self, r: dict) -> None:
        gpu = r["gpu"]
        if gpu:
            self.chip_gpu.set_state("ok", f"GPU: {gpu.name.replace('NVIDIA GeForce ', '')} · {gpu.memory_total_mb // 1024} GB")
        else:
            self.chip_gpu.set_state("warn", "GPU: no NVIDIA GPU found")
        if r["obs"]:
            self.chip_vcam.set_state("ok", "Virtual camera: OBS installed")
        else:
            self.chip_vcam.set_state("warn", "Virtual camera: install OBS Studio")
        if r["cable"]:
            self.chip_cable.set_state("ok", f"Audio cable: {r['cable']}")
        else:
            self.chip_cable.set_state("warn", "Audio cable: none (calls hear your mic)")

    def _on_ctx_changed(self, key: str) -> None:
        if key == "source" and self.ctx.settings.face.source_path:
            self._show_thumb(self.ctx.settings.face.source_path)
        elif key == "camera":
            idx = self.camera.findData(self.ctx.settings.face.camera_index)
            if idx >= 0 and idx != self.camera.currentIndex():
                self.camera.blockSignals(True)
                self.camera.setCurrentIndex(idx)
                self.camera.blockSignals(False)
        elif key == "vcam":
            self.vcam_toggle.set_silently(self.ctx.settings.face.virtual_camera)
        elif key == "cameras":
            self._refresh_cameras()


def _latency_ms(st: dict) -> float:
    engine = st.get("engine") or {}
    perf = st.get("perf") or {}
    sec = (engine.get("latency_sec") or 0) + (engine.get("chunk_sec") or 0)
    ms = sum(perf.get(k) or 0 for k in ("input_queue_ms", "output_queue_ms", "device_in_delay_ms", "device_out_delay_ms"))
    return sec * 1000 + ms
