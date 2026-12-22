"""Voice: models, audio routing, conversion settings and the voice GPU."""

from __future__ import annotations

import time
from pathlib import Path

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QFileDialog,
    QGridLayout,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from altero.ui.context import AppContext
from altero.ui.widgets import Card, LabeledSlider, NoWheelCombo, Toggle, page_header

DEFAULT_DEVICE = "__default__"
NO_MONITOR = "__none__"


class VoicePage(QWidget):
    def __init__(self, ctx: AppContext):
        super().__init__()
        self.setObjectName("page")
        self.ctx = ctx
        self._models: list[dict] = []
        self._selected = None
        self._devices: list[dict] = []
        self._route: dict = {}
        self._route_shown = False
        self._samples: list[dict] = []
        self._samples_active = False
        self._samples_polled = 0.0

        content = QWidget()
        content.setObjectName("page")
        col = QVBoxLayout(content)
        col.setContentsMargins(24, 20, 24, 24)
        col.setSpacing(14)
        col.addWidget(page_header(
            "VOICE",
            "Real-time voice conversion with RVC v2 models. Only use a voice you own or have permission to use."))

        grid = QGridLayout()
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(14)
        col.addLayout(grid)

        # Models
        models = Card("VOICE MODELS", "Add an RVC v2 .pth file, optionally with its .index file.")
        self.model_list = QListWidget()
        self.model_list.setMinimumHeight(170)
        self.model_list.itemDoubleClicked.connect(lambda _i: self._select())
        models.body.addWidget(self.model_list)
        row = QHBoxLayout()
        self.btn_select = QPushButton("Use selected")
        self.btn_select.setObjectName("primary")
        self.btn_select.clicked.connect(self._select)
        add = QPushButton("Add model…")
        add.clicked.connect(self._add_model)
        delete = QPushButton("Delete")
        delete.setObjectName("danger")
        delete.clicked.connect(self._delete)
        row.addWidget(self.btn_select)
        row.addWidget(add)
        row.addStretch(1)
        row.addWidget(delete)
        models.body.addLayout(row)
        grid.addWidget(models, 0, 0)

        # Samples
        samples = Card("SAMPLE VOICES", "Free sample models from VCClient's repository. Each has its own terms of use. Read them before using a voice.")
        self.sample_list = QListWidget()
        self.sample_list.setMinimumHeight(170)
        samples.body.addWidget(self.sample_list)
        srow = QHBoxLayout()
        dl = QPushButton("Download")
        dl.clicked.connect(self._download_sample)
        terms = QPushButton("View terms")
        terms.clicked.connect(self._open_terms)
        srow.addWidget(dl)
        srow.addWidget(terms)
        srow.addStretch(1)
        samples.body.addLayout(srow)
        grid.addWidget(samples, 0, 1)

        # Devices
        dev = Card("AUDIO ROUTING", "To use the voice in a call, set Output to your virtual cable "
                   "('CABLE Input') and pick 'CABLE Output' as the microphone in the call app.")
        self.in_dev = NoWheelCombo()
        self.out_dev = NoWheelCombo()
        self.mon_dev = NoWheelCombo()
        for label, box in (("Microphone", self.in_dev), ("Output", self.out_dev), ("Monitor (hear yourself)", self.mon_dev)):
            r = QHBoxLayout()
            lab = QLabel(label)
            lab.setMinimumWidth(150)
            r.addWidget(lab)
            r.addWidget(box, 1)
            dev.body.addLayout(r)
        drow = QHBoxLayout()
        apply_dev = QPushButton("Apply devices")
        apply_dev.setObjectName("primary")
        apply_dev.clicked.connect(self._apply_devices)
        refresh = QPushButton("Refresh")
        refresh.clicked.connect(ctx.voice.refresh_devices)
        drow.addWidget(apply_dev)
        drow.addWidget(refresh)
        drow.addStretch(1)
        dev.body.addLayout(drow)
        grid.addWidget(dev, 1, 0)

        # Conversion
        conv = Card("CONVERSION", "Settings are saved per model.")
        self.pitch = LabeledSlider("Pitch", -24, 24, 0, 1, lambda v: f"{v:+.0f} st", "Semitones. Male → female is often +8 to +12.")
        self.pitch.valueCommitted.connect(lambda v: self._patch("pitch_shift", int(v)))
        self.index = LabeledSlider("Index ratio", 0, 1, 0, 0.05, lambda v: f"{v:.2f}", "How strongly the model's .index shapes the accent and timbre. Needs an index file.")
        self.index.valueCommitted.connect(lambda v: self._patch("index_ratio", round(v, 2)))
        self.protect = LabeledSlider("Protect", 0, 0.5, 0.5, 0.01, lambda v: "off" if v >= 0.5 else f"{v:.2f}", "Protects breaths and consonants from artifacts (0.5 = off)")
        self.protect.valueCommitted.connect(lambda v: self._patch("protect", round(v, 2)))
        self.chunk = LabeledSlider("Chunk", 0.04, 0.5, 0.08, 0.01, lambda v: f"{v * 1000:.0f} ms", "Bigger is steadier but adds delay")
        self.chunk.valueCommitted.connect(lambda v: self._patch("chunk_sec", round(v, 2)))
        self.in_gain = LabeledSlider("Input gain", -30, 24, 0, 1, lambda v: f"{v:+.0f} dB")
        self.in_gain.valueCommitted.connect(lambda v: self._patch("input_gain_db", float(v)))
        self.out_gain = LabeledSlider("Output gain", -30, 24, 0, 1, lambda v: f"{v:+.0f} dB")
        self.out_gain.valueCommitted.connect(lambda v: self._patch("output_gain_db", float(v)))
        self.mon_gain = LabeledSlider("Monitor gain", -30, 24, 0, 1, lambda v: f"{v:+.0f} dB")
        self.mon_gain.valueCommitted.connect(lambda v: self._patch("monitor_gain_db", float(v)))
        self.model_sliders = (self.pitch, self.index, self.protect, self.chunk)
        for w in (self.pitch, self.index, self.protect, self.chunk, self.in_gain, self.out_gain, self.mon_gain):
            conv.body.addWidget(w)
        self.passthrough = Toggle("Passthrough (bypass conversion)", False, "Send your real voice through unchanged")
        self.passthrough.toggled.connect(lambda v: self._patch("passthrough", v))
        conv.body.addWidget(self.passthrough)
        grid.addWidget(conv, 1, 1)

        # GPU + performance
        gpu = Card("ENGINE", "Running voice on a different GPU from the face swap keeps both smooth.")
        self.adapter = NoWheelCombo()
        self.adapter.activated.connect(self._on_adapter)
        r = QHBoxLayout()
        lab = QLabel("Voice GPU")
        lab.setMinimumWidth(150)
        r.addWidget(lab)
        r.addWidget(self.adapter, 1)
        gpu.body.addLayout(r)
        self.engine_line = QLabel("—")
        self.engine_line.setObjectName("stat")
        self.engine_line.setWordWrap(True)
        self.perf_line = QLabel("")
        self.perf_line.setObjectName("stat")
        self.perf_line.setWordWrap(True)
        self.shared_line = QLabel("")
        self.shared_line.setObjectName("muted")
        gpu.body.addWidget(self.engine_line)
        gpu.body.addWidget(self.perf_line)
        gpu.body.addWidget(self.shared_line)
        grid.addWidget(gpu, 2, 0, 1, 2)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        col.addStretch(1)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        scroll.setWidget(content)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(scroll)

        v = ctx.voice
        v.models_changed.connect(self._on_models)
        v.devices_changed.connect(self._on_devices)
        v.settings_changed.connect(self._on_settings)
        v.samples_changed.connect(self._on_samples)
        v.state_changed.connect(self._on_state)
        v.server_ready.connect(self._on_ready)
        self._set_model_controls(False)

    # ---- server data -------------------------------------------------------

    def _on_ready(self, ok: bool) -> None:
        self.adapter.clear()
        self.adapter.addItem("Auto (non-NVIDIA first)", "")
        for a in self.ctx.voice.adapters:
            self.adapter.addItem(f"{a.index}: {a.name}", a.name)
        i = self.adapter.findData(self.ctx.settings.voice.gpu_adapter_name)
        self.adapter.setCurrentIndex(max(i, 0))
        if not ok:
            self.engine_line.setText("Voice engine not running. See the System page.")

    def _on_models(self, models: list, selected) -> None:
        self._models, self._selected = models, selected
        current = self.model_list.currentItem().data(Qt.ItemDataRole.UserRole) if self.model_list.currentItem() else None
        self.model_list.clear()
        for m in models:
            bits = [m.get("name") or m["id"], f"{(m.get('sample_rate') or 0) // 1000} kHz"]
            if m.get("has_index"):
                bits.append("index")
            if m["id"] == selected:
                bits.append("● in use")
            item = QListWidgetItem("  ·  ".join(bits))
            item.setData(Qt.ItemDataRole.UserRole, m["id"])
            self.model_list.addItem(item)
            if m["id"] in (current, selected):
                self.model_list.setCurrentItem(item)
        self._set_model_controls(selected is not None)

    def _on_devices(self, devices: list) -> None:
        self._devices = devices
        self._fill_devices()

    def _fill_devices(self) -> None:
        for box, kind in ((self.in_dev, "input"), (self.out_dev, "output")):
            box.clear()
            box.addItem("System default", DEFAULT_DEVICE)
            for d in self._devices:
                if d.get(kind):
                    box.addItem(d.get("name") or d["id"], d["id"])
        self.mon_dev.clear()
        self.mon_dev.addItem("Off", NO_MONITOR)
        for d in self._devices:
            if d.get("output"):
                self.mon_dev.addItem(d.get("name") or d["id"], d["id"])
        self._show_route()

    def _show_route(self) -> None:
        if not self._route or not self._devices:
            return
        for box, key, empty in ((self.in_dev, "input_device", DEFAULT_DEVICE),
                                (self.out_dev, "output_device", DEFAULT_DEVICE),
                                (self.mon_dev, "monitor_device", NO_MONITOR)):
            wanted = self._route.get(key)
            idx = box.findData(wanted if wanted else empty)
            if idx < 0 and wanted:  # route may hold a name substring
                idx = next((i for i in range(box.count()) if wanted.lower() in box.itemText(i).lower()), -1)
            box.setCurrentIndex(max(idx, 0))
        self._route_shown = True

    def _on_settings(self, settings: dict) -> None:
        model = settings.get("model") or {}
        glob = settings.get("global") or {}
        if model:
            self.pitch.set_value_silently(model.get("pitch_shift", 0))
            self.index.set_value_silently(model.get("index_ratio", 0))
            self.protect.set_value_silently(model.get("protect", 0.5))
            self.chunk.set_value_silently(model.get("chunk_sec", 0.08))
        self.in_gain.set_value_silently(glob.get("input_gain_db", 0))
        self.out_gain.set_value_silently(glob.get("output_gain_db", 0))
        self.mon_gain.set_value_silently(glob.get("monitor_gain_db", 0))
        self.passthrough.set_silently(bool(glob.get("passthrough", False)))
        self._set_model_controls(settings.get("model_id") is not None)

    def _on_samples(self, samples: list) -> None:
        self._samples = samples
        current = self.sample_list.currentRow()
        self.sample_list.clear()
        for s in samples:
            state = s.get("state", "available")
            prog = s.get("progress") or {}
            if state == "downloading" and prog.get("total"):
                state = f"downloading {100 * prog.get('bytes', 0) / prog['total']:.0f}%"
            size = (s.get("bytes") or 0) / 1e6
            item = QListWidgetItem(f"{s.get('name')}  ·  {size:.0f} MB  ·  {state}")
            item.setData(Qt.ItemDataRole.UserRole, s.get("id"))
            self.sample_list.addItem(item)
        if 0 <= current < self.sample_list.count():
            self.sample_list.setCurrentRow(current)

    def _on_state(self, st: dict) -> None:
        if st.get("route") and st["route"] != self._route:
            self._route = st["route"]
            self._show_route()
        engine = st.get("engine") or {}
        perf = st.get("perf") or {}
        state = st.get("state", "?")
        if engine:
            self.engine_line.setText(
                f"{state.upper()} · {engine.get('backend', '?')} · {engine.get('description') or ''}".strip(" ·"))
        else:
            self.engine_line.setText(f"{state.upper()} · engine builds when you go live")
        if state == "running":
            self.perf_line.setText(
                f"process p50 {perf.get('proc_ms_p50', 0):.1f} ms · p99 {perf.get('proc_ms_p99', 0):.1f} ms · "
                f"chunk {1000 * (engine.get('chunk_sec') or 0):.0f} ms · missed deadlines {perf.get('deadline_misses', 0)}")
        else:
            self.perf_line.setText("")
        shared = st.get("shared_models") or {}
        lines = []
        for k in ("hubert", "rmvpe"):
            f = shared.get(k) or {}
            if f.get("state") and f["state"] != "ready":
                pct = f" {100 * f.get('bytes', 0) / f['total']:.0f}%" if f.get("total") else ""
                lines.append(f"{k.upper()}: {f['state']}{pct}")
        self.shared_line.setText("Base models  " + "  ·  ".join(lines) if lines else "")
        # Sample download progress is reported in status; refresh the list
        # (at most once a second) only while a download is actually moving.
        active = [s for s in st.get("samples") or [] if s.get("state") in ("queued", "downloading", "installing")]
        now = time.monotonic()
        if (active or self._samples_active) and now - self._samples_polled > 1.0:
            self._samples_polled = now
            self.ctx.voice.refresh_samples()
        self._samples_active = bool(active)

    # ---- actions -----------------------------------------------------------

    def _set_model_controls(self, enabled: bool) -> None:
        for w in self.model_sliders:
            w.setEnabled(enabled)

    def _patch(self, key: str, value) -> None:
        if key in ("pitch_shift", "index_ratio", "protect", "chunk_sec") and self._selected is None:
            self.ctx.status.emit("Select a voice model first.")
            return
        self.ctx.voice.patch({key: value})

    def _current_model_id(self):
        item = self.model_list.currentItem()
        return item.data(Qt.ItemDataRole.UserRole) if item else None

    def _select(self) -> None:
        model_id = self._current_model_id()
        if model_id:
            self.ctx.voice.select_model(model_id)

    def _add_model(self) -> None:
        pth, _f = QFileDialog.getOpenFileName(self, "Choose an RVC v2 model", "", "RVC model (*.pth)")
        if not pth:
            return
        name, ok = QInputDialog.getText(self, "Model name", "Name for this voice:", text=Path(pth).stem)
        if not ok or not name.strip():
            return
        index = None
        if QMessageBox.question(self, "Index file", "Does this model have an .index file to add as well?") == QMessageBox.StandardButton.Yes:
            idx, _f = QFileDialog.getOpenFileName(self, "Choose the .index file", str(Path(pth).parent), "RVC index (*.index)")
            index = Path(idx) if idx else None
        self.ctx.voice.upload_model(Path(pth), name.strip(), index)

    def _delete(self) -> None:
        model_id = self._current_model_id()
        if not model_id:
            return
        name = next((m.get("name") for m in self._models if m["id"] == model_id), model_id)
        if QMessageBox.question(self, "Delete voice model", f"Delete '{name}' from Altero?") == QMessageBox.StandardButton.Yes:
            self.ctx.voice.delete_model(model_id)

    def _current_sample(self) -> dict | None:
        row = self.sample_list.currentRow()
        return self._samples[row] if 0 <= row < len(self._samples) else None

    def _download_sample(self) -> None:
        s = self._current_sample()
        if not s:
            return
        terms = s.get("terms_url") or "the sample's page"
        msg = (f"'{s.get('name')}' is provided by {s.get('credit') or 'its creator'} under its own terms of use "
               f"({terms}).\n\nDownload it?")
        if QMessageBox.question(self, "Sample voice terms", msg) == QMessageBox.StandardButton.Yes:
            self.ctx.voice.download_sample(s["id"])

    def _open_terms(self) -> None:
        s = self._current_sample()
        if s and s.get("terms_url"):
            QDesktopServices.openUrl(QUrl(s["terms_url"]))

    def _apply_devices(self) -> None:
        def pick(box, empty):
            data = box.currentData()
            return None if data in (None, empty) else data
        inp, out, mon = pick(self.in_dev, DEFAULT_DEVICE), pick(self.out_dev, DEFAULT_DEVICE), pick(self.mon_dev, NO_MONITOR)
        if mon is not None and mon == out:
            self.ctx.status.emit("The monitor device must be different from the output device.")
            return
        self.ctx.voice.set_devices(inp, out, mon)

    def _on_adapter(self, _i: int) -> None:
        name = self.adapter.currentData()
        adapter = next((a for a in self.ctx.voice.adapters if a.name == name), None)
        self.ctx.voice.set_gpu_adapter(adapter)
        self.ctx.notify("voice_gpu")
