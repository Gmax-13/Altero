"""Files: swap the face in a saved photo or video."""

from __future__ import annotations

import os

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QFileDialog,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from altero.ui.context import AppContext
from altero.ui.widgets import Card, LabeledSlider, NoWheelCombo, Toggle, page_header, rounded_thumbnail

IMAGE_EXT = (".png", ".jpg", ".jpeg", ".bmp", ".webp")
VIDEO_EXT = (".mp4", ".mkv")


class FilesPage(QWidget):
    def __init__(self, ctx: AppContext):
        super().__init__()
        self.setObjectName("page")
        self.ctx = ctx
        self.target = ""
        self.output = ""
        f = ctx.settings.files

        col = QVBoxLayout(self)
        col.setContentsMargins(24, 20, 24, 24)
        col.setSpacing(14)
        col.addWidget(page_header("FILES", "Swap the face in a saved photo or video. Uses the source face from the Face page."))

        grid = QGridLayout()
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(14)
        col.addLayout(grid)

        src = Card("SOURCE FACE")
        self.src_thumb = QLabel("Choose a face on the Face page")
        self.src_thumb.setObjectName("muted")
        self.src_thumb.setWordWrap(True)
        self.src_thumb.setFixedSize(160, 160)
        self.src_thumb.setAlignment(Qt.AlignmentFlag.AlignCenter)
        src.body.addWidget(self.src_thumb, 0, Qt.AlignmentFlag.AlignHCenter)
        grid.addWidget(src, 0, 0)

        tgt = Card("TARGET")
        self.tgt_thumb = QLabel("No file chosen")
        self.tgt_thumb.setObjectName("muted")
        self.tgt_thumb.setFixedSize(160, 160)
        self.tgt_thumb.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.tgt_name = QLabel("")
        self.tgt_name.setObjectName("muted")
        self.tgt_name.setWordWrap(True)
        pick = QPushButton("Choose photo or video…")
        pick.clicked.connect(self._choose_target)
        tgt.body.addWidget(self.tgt_thumb, 0, Qt.AlignmentFlag.AlignHCenter)
        tgt.body.addWidget(self.tgt_name)
        tgt.body.addWidget(pick)
        grid.addWidget(tgt, 0, 1)

        opts = Card("OPTIONS", "Face settings (opacity, masking, enhancer…) come from the Face page.")
        self.nsfw = Toggle("Skip explicit content", f.nsfw_filter, "Refuse to process nude or graphic targets")
        self.nsfw.toggled.connect(lambda v: self._set("nsfw_filter", v))
        self.keep_fps = Toggle("Keep original frame rate", f.keep_fps)
        self.keep_fps.toggled.connect(lambda v: self._set("keep_fps", v))
        self.keep_audio = Toggle("Keep audio", f.keep_audio)
        self.keep_audio.toggled.connect(lambda v: self._set("keep_audio", v))
        self.encoder = NoWheelCombo()
        for name in ("libx264", "libx265", "libvpx-vp9"):
            self.encoder.addItem(name, name)
        self.encoder.setCurrentIndex(max(0, self.encoder.findData(f.video_encoder)))
        self.encoder.currentIndexChanged.connect(lambda _i: self._set("video_encoder", self.encoder.currentData()))
        self.quality = LabeledSlider("Video quality (CRF)", 0, 51, f.video_quality, 1, lambda v: f"{v:.0f}",
                                     "Lower is better quality and bigger files. 18 is visually lossless.")
        self.quality.valueChanged.connect(lambda v: self._set("video_quality", int(v)))
        for w in (self.nsfw, self.keep_fps, self.keep_audio):
            opts.body.addWidget(w)
        enc = QHBoxLayout()
        lab = QLabel("Video encoder")
        lab.setMinimumWidth(120)
        enc.addWidget(lab)
        enc.addWidget(self.encoder, 1)
        opts.body.addLayout(enc)
        opts.body.addWidget(self.quality)
        grid.addWidget(opts, 0, 2)
        for c in range(3):
            grid.setColumnStretch(c, 1)

        run = Card("RUN")
        row = QHBoxLayout()
        self.start = QPushButton("Start…")
        self.start.setObjectName("primary")
        self.start.clicked.connect(self._start)
        self.open_btn = QPushButton("Show output")
        self.open_btn.setEnabled(False)
        self.open_btn.clicked.connect(self._open_output)
        row.addWidget(self.start)
        row.addWidget(self.open_btn)
        row.addStretch(1)
        run.body.addLayout(row)
        self.progress = QProgressBar()
        self.progress.setRange(0, 1)
        self.progress.setValue(0)
        self.progress.setTextVisible(False)
        self.result = QLabel("")
        self.result.setObjectName("muted")
        self.result.setWordWrap(True)
        run.body.addWidget(self.progress)
        run.body.addWidget(self.result)
        col.addWidget(run)
        col.addStretch(1)

        ctx.face.job_finished.connect(self._on_finished)
        ctx.changed.connect(self._on_ctx_changed)
        self._show_source()

    def _set(self, field: str, value) -> None:
        setattr(self.ctx.settings.files, field, value)
        self.ctx.notify("files")

    def _show_source(self) -> None:
        path = self.ctx.settings.face.source_path
        pix = rounded_thumbnail(path, 160) if path else None
        if pix is not None:
            self.src_thumb.setPixmap(pix)

    def _on_ctx_changed(self, key: str) -> None:
        if key == "source":
            self._show_source()

    def _choose_target(self) -> None:
        path, _f = QFileDialog.getOpenFileName(
            self, "Choose a photo or video", os.path.dirname(self.target) if self.target else "",
            "Photos and videos (*.png *.jpg *.jpeg *.bmp *.webp *.mp4 *.mkv)")
        if not path:
            return
        self.target = path
        self.tgt_name.setText(os.path.basename(path))
        pix = rounded_thumbnail(path, 160) if path.lower().endswith(IMAGE_EXT) else _video_thumb(path, 160)
        if pix is not None:
            self.tgt_thumb.setPixmap(pix)
        else:
            self.tgt_thumb.setText("video")

    def _start(self) -> None:
        source = self.ctx.settings.face.source_path
        if not source:
            self.ctx.status.emit("Choose a source face on the Face page first.")
            return
        if not self.target:
            self.ctx.status.emit("Choose a target photo or video first.")
            return
        is_video = self.target.lower().endswith(VIDEO_EXT)
        base, ext = os.path.splitext(os.path.basename(self.target))
        folder = self.ctx.settings.files.last_output_dir or os.path.dirname(self.target)
        suggested = os.path.join(folder, f"{base}-altero{'.mp4' if is_video else ext}")
        filt = "Video (*.mp4)" if is_video else "Image (*.png *.jpg *.jpeg *.bmp *.webp)"
        out, _f = QFileDialog.getSaveFileName(self, "Save output as", suggested, filt)
        if not out:
            return
        self.output = out
        self._set("last_output_dir", os.path.dirname(out))
        self.start.setEnabled(False)
        self.open_btn.setEnabled(False)
        self.progress.setRange(0, 0)  # busy
        self.result.setText("Processing… progress messages appear in the status bar.")
        self.ctx.face.process_file(source, self.target, out, self.ctx.settings.files)

    def _on_finished(self, ok: bool, message: str) -> None:
        self.start.setEnabled(True)
        self.progress.setRange(0, 1)
        self.progress.setValue(1 if ok else 0)
        self.result.setText(f"Saved to {message}" if ok else message)
        self.open_btn.setEnabled(ok)

    def _open_output(self) -> None:
        if self.output:
            QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.dirname(self.output)))


def _video_thumb(path: str, size: int):
    import cv2
    from PySide6.QtGui import QPixmap

    cap = cv2.VideoCapture(path)
    ok, frame = cap.read()
    cap.release()
    if not ok:
        return None
    from altero.face_engine import bgr_to_qimage

    image = bgr_to_qimage(frame)
    side = min(image.width(), image.height())
    image = image.copy((image.width() - side) // 2, (image.height() - side) // 2, side, side)
    return QPixmap.fromImage(image.scaled(size, size, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
