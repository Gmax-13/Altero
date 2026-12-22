"""Face: every face-swap setting, applied live."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFileDialog,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from altero.ui.context import AppContext
from altero.ui.widgets import Card, LabeledSlider, NoWheelCombo, Toggle, page_header, rounded_thumbnail

RESOLUTIONS = [("640 × 480 (fastest)", (640, 480)), ("960 × 540", (960, 540)),
               ("1280 × 720 (HD)", (1280, 720)), ("1920 × 1080 (Full HD)", (1920, 1080))]
DET_SIZES = [("640 (most accurate)", 640), ("320 (faster)", 320), ("160 (fastest)", 160)]
ENHANCERS = [("None (best for live)", "none"), ("GFPGAN", "gfpgan"), ("GPEN-512", "gpen512"), ("GPEN-256", "gpen256")]


class FacePage(QWidget):
    def __init__(self, ctx: AppContext):
        super().__init__()
        self.setObjectName("page")
        self.ctx = ctx
        s = ctx.settings.face

        content = QWidget()
        content.setObjectName("page")
        col = QVBoxLayout(content)
        col.setContentsMargins(24, 20, 24, 24)
        col.setSpacing(14)
        col.addWidget(page_header("FACE", "Choose the face to wear and tune how it blends with yours. Changes apply instantly, even while live."))

        grid = QGridLayout()
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(14)
        col.addLayout(grid)

        # Source
        src = Card("SOURCE FACE", "A clear, front-facing, well-lit photo works best.")
        row = QHBoxLayout()
        self.thumb = QLabel("no face")
        self.thumb.setFixedSize(120, 120)
        self.thumb.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.thumb.setStyleSheet("border:1px dashed #2e1d4d; border-radius:12px; color:#8d7fb3;")
        btns = QVBoxLayout()
        choose = QPushButton("Choose photo…")
        choose.setObjectName("primary")
        choose.clicked.connect(self._choose)
        self.src_state = QLabel("")
        self.src_state.setObjectName("muted")
        self.src_state.setWordWrap(True)
        btns.addWidget(choose)
        btns.addWidget(self.src_state)
        btns.addStretch(1)
        row.addWidget(self.thumb)
        row.addLayout(btns, 1)
        src.body.addLayout(row)
        grid.addWidget(src, 0, 0)

        # Camera
        cam = Card("CAMERA")
        self.camera = NoWheelCombo()
        self.camera.currentIndexChanged.connect(self._on_camera)
        refresh = QPushButton("Refresh cameras")
        refresh.clicked.connect(lambda: ctx.notify("cameras"))
        cam_row = QHBoxLayout()
        cam_row.addWidget(self.camera, 1)
        cam_row.addWidget(refresh)
        cam.body.addLayout(cam_row)
        self.resolution = self._combo(RESOLUTIONS, tuple(s.resolution), self._on_resolution)
        self.det = self._combo(DET_SIZES, s.det_size, self._on_det)
        cam.body.addWidget(_labeled("Capture size", self.resolution, "Applies the next time you go live."))
        cam.body.addWidget(_labeled("Face detection", self.det, "Lower is faster but misses small or distant faces."))
        self.mirror = Toggle("Mirror (selfie view)", s.mirror)
        self.mirror.toggled.connect(lambda v: self._set("mirror", v))
        cam.body.addWidget(self.mirror)
        grid.addWidget(cam, 0, 1)

        # Swap
        swap = Card("SWAP")
        self.opacity = LabeledSlider("Opacity", 0, 100, s.opacity, 1, lambda v: f"{v:.0f}%",
                                     "0% shows your real face, 100% the full swap")
        self.opacity.valueChanged.connect(lambda v: self._set("opacity", int(v)))
        self.sharp = LabeledSlider("Sharpness", 0, 5, s.sharpness / 10, 0.1, lambda v: f"{v:.1f}",
                                   "Sharpen the swapped face")
        self.sharp.valueChanged.connect(lambda v: self._set("sharpness", round(v * 10)))
        swap.body.addWidget(self.opacity)
        swap.body.addWidget(self.sharp)
        toggles = QGridLayout()
        self.many = Toggle("Every face in view", s.many_faces, "Swap all detected faces instead of only one")
        self.many.toggled.connect(lambda v: self._set("many_faces", v))
        self.poisson = Toggle("Poisson blend", s.poisson_blend, "Smoother edges; costs some FPS")
        self.poisson.toggled.connect(lambda v: self._set("poisson_blend", v))
        self.color = Toggle("Fix bluish webcam", s.color_correction, "Correct a blue/green colour cast")
        self.color.toggled.connect(lambda v: self._set("color_correction", v))
        self.asyncs = Toggle("Async swap", s.async_swap, "Run the swap model off the camera loop. Smoother on slower GPUs, one frame behind.")
        self.asyncs.toggled.connect(lambda v: self._set("async_swap", v))
        for i, w in enumerate((self.many, self.poisson, self.color, self.asyncs)):
            toggles.addWidget(w, i // 2, i % 2)
        swap.body.addLayout(toggles)
        grid.addWidget(swap, 1, 0)

        # Masking
        mask = Card("MASKING")
        self.mouth = LabeledSlider("Mouth", 0, 100, s.mouth_mask, 1, lambda v: "off" if v == 0 else f"{v:.0f}%",
                                   "Keep your own mouth (0 = off, 100 = mouth down to the chin). Makes speech look natural.")
        self.mouth.valueChanged.connect(lambda v: self._set("mouth_mask", int(v)))
        self.forehead = LabeledSlider("Forehead", 0, 100, s.forehead, 1, lambda v: f"{v:.0f}%",
                                      "Keep more of your own hairline and forehead")
        self.forehead.valueChanged.connect(lambda v: self._set("forehead", int(v)))
        mask.body.addWidget(self.mouth)
        mask.body.addWidget(self.forehead)
        grid.addWidget(mask, 1, 1)

        # Quality + output
        qual = Card("ENHANCER", "Restores detail on the swapped face. Each option costs a lot of FPS, so leave it off for live calls.")
        self.enhancer = self._combo(ENHANCERS, s.enhancer, lambda v: self._set("enhancer", v))
        qual.body.addWidget(self.enhancer)
        grid.addWidget(qual, 2, 0)

        out = Card("OUTPUT", "With the virtual camera on, choose 'OBS Virtual Camera' as the camera in Zoom, Meet, Teams, Discord or OBS.")
        self.vcam = Toggle("Send to virtual camera", s.virtual_camera)
        self.vcam.toggled.connect(self._on_vcam)
        out.body.addWidget(self.vcam)
        grid.addWidget(out, 2, 1)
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

        ctx.changed.connect(self._on_ctx_changed)
        ctx.face.source_loaded.connect(self._on_source_loaded)
        self._fill_cameras()
        if s.source_path:
            self._show_thumb(s.source_path)

    # ---- helpers ---------------------------------------------------------

    def _combo(self, options, current, on_change) -> NoWheelCombo:
        box = NoWheelCombo()
        for label, value in options:
            box.addItem(label, value)
        for i in range(box.count()):
            if box.itemData(i) == current:
                box.setCurrentIndex(i)
        box.currentIndexChanged.connect(lambda _i: on_change(box.currentData()))
        return box

    def _set(self, field: str, value) -> None:
        setattr(self.ctx.settings.face, field, value)
        self.ctx.face.apply_settings()
        self.ctx.notify("face")

    def _show_thumb(self, path: str) -> None:
        pix = rounded_thumbnail(path, 120)
        if pix is not None:
            self.thumb.setPixmap(pix)
            self.thumb.setStyleSheet("border:none;")

    # ---- handlers --------------------------------------------------------

    def _choose(self) -> None:
        path, _f = QFileDialog.getOpenFileName(self, "Choose a face", self.ctx.settings.face.source_path or "",
                                               "Images (*.png *.jpg *.jpeg *.bmp *.webp)")
        if path:
            self._show_thumb(path)
            self.src_state.setText("Analysing face…")
            self.ctx.face.set_source(path)
            self.ctx.notify("source")

    def _on_source_loaded(self, path: str, ok: bool) -> None:
        self._show_thumb(path)
        self.src_state.setText("Face ready." if ok else "No face found. Try another photo.")

    def _fill_cameras(self) -> None:
        self.camera.blockSignals(True)
        self.camera.clear()
        for i, name in enumerate(self.ctx.cameras):
            if name != "OBS Virtual Camera":
                self.camera.addItem(name, i)
        idx = self.camera.findData(self.ctx.settings.face.camera_index)
        if idx >= 0:
            self.camera.setCurrentIndex(idx)
        self.camera.blockSignals(False)

    def _on_camera(self, _i: int) -> None:
        data = self.camera.currentData()
        if data is not None:
            self.ctx.settings.face.camera_index = data
            self.ctx.notify("camera")

    def _on_resolution(self, value) -> None:
        self.ctx.settings.face.resolution = tuple(value)
        self.ctx.notify("face")
        self.ctx.status.emit(f"Capture size {value[0]}×{value[1]} applies the next time you go live.")

    def _on_det(self, value) -> None:
        self._set("det_size", int(value))

    def _on_vcam(self, on: bool) -> None:
        self.ctx.settings.face.virtual_camera = on
        self.ctx.notify("vcam")

    def _on_ctx_changed(self, key: str) -> None:
        s = self.ctx.settings.face
        if key in ("camera", "cameras"):
            self._fill_cameras()
        elif key == "source" and s.source_path:
            self._show_thumb(s.source_path)
        elif key == "vcam":
            self.vcam.set_silently(s.virtual_camera)


def _labeled(text: str, widget: QWidget, hint: str = "") -> QWidget:
    w = QWidget()
    r = QHBoxLayout(w)
    r.setContentsMargins(0, 0, 0, 0)
    label = QLabel(text)
    label.setMinimumWidth(120)
    if hint:
        label.setToolTip(hint)
        widget.setToolTip(hint)
    r.addWidget(label)
    r.addWidget(widget, 1)
    return w
