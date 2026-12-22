"""Reusable Altero widgets."""

from __future__ import annotations

from typing import Callable

from PySide6.QtCore import QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QImage, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QSizePolicy,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from altero.ui import theme


class Card(QFrame):
    def __init__(self, title: str = "", subtitle: str = "", parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("card")
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(16, 14, 16, 16)
        self.body.setSpacing(10)
        # Keep content packed at the top when a grid row makes the card taller.
        self.body.setAlignment(Qt.AlignmentFlag.AlignTop)
        if title:
            t = QLabel(title)
            t.setObjectName("sectionTitle")
            self.body.addWidget(t)
        if subtitle:
            s = QLabel(subtitle)
            s.setObjectName("muted")
            s.setWordWrap(True)
            self.body.addWidget(s)


class NoWheelSlider(QSlider):
    """Sliders inside scroll areas shouldn't steal the mouse wheel."""

    def wheelEvent(self, event):
        event.ignore()


class NoWheelCombo(QComboBox):
    def wheelEvent(self, event):
        event.ignore()


class LabeledSlider(QWidget):
    """Label, slider and live value readout on one row.

    The slider is integer-based; ``scale`` converts to the real value.
    ``valueCommitted`` fires on release (or keyboard change), which is when
    engine settings should be sent.
    """

    valueChanged = Signal(float)
    valueCommitted = Signal(float)

    def __init__(self, label: str, minimum: float, maximum: float, value: float, step: float = 1.0,
                 fmt: Callable[[float], str] = lambda v: f"{v:g}", tooltip: str = "",
                 parent: QWidget | None = None):
        super().__init__(parent)
        self._step = step
        self._fmt = fmt
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        self.label = QLabel(label)
        self.label.setMinimumWidth(120)
        self.slider = NoWheelSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(round(minimum / step), round(maximum / step))
        self.slider.setValue(round(value / step))
        self.readout = QLabel(fmt(value))
        self.readout.setObjectName("value")
        self.readout.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        row.addWidget(self.label)
        row.addWidget(self.slider, 1)
        row.addWidget(self.readout)
        if tooltip:
            for w in (self.label, self.slider):
                w.setToolTip(tooltip)
        self.slider.valueChanged.connect(self._on_change)
        self.slider.sliderReleased.connect(lambda: self.valueCommitted.emit(self.value()))

    def _on_change(self, raw: int) -> None:
        v = raw * self._step
        self.readout.setText(self._fmt(v))
        self.valueChanged.emit(v)
        if not self.slider.isSliderDown():
            self.valueCommitted.emit(v)

    def value(self) -> float:
        return round(self.slider.value() * self._step, 6)

    def set_value_silently(self, value: float) -> None:
        self.slider.blockSignals(True)
        self.slider.setValue(round(value / self._step))
        self.slider.blockSignals(False)
        self.readout.setText(self._fmt(value))


class Toggle(QCheckBox):
    """Switch-style checkbox: a neon pill with a sliding knob, then the label."""

    TRACK_W, TRACK_H, GAP = 36, 20, 10

    def __init__(self, text: str, checked: bool = False, tooltip: str = "", parent: QWidget | None = None):
        super().__init__(text, parent)
        self.setChecked(checked)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        if tooltip:
            self.setToolTip(tooltip)

    def set_silently(self, checked: bool) -> None:
        self.blockSignals(True)
        self.setChecked(checked)
        self.blockSignals(False)
        self.update()

    def sizeHint(self) -> QSize:
        fm = self.fontMetrics()
        return QSize(self.TRACK_W + self.GAP + fm.horizontalAdvance(self.text()) + 4,
                     max(self.TRACK_H + 4, fm.height() + 4))

    def minimumSizeHint(self) -> QSize:
        return self.sizeHint()

    def hitButton(self, pos) -> bool:
        return self.rect().contains(pos)

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        y = (self.height() - self.TRACK_H) / 2
        track = QRectF(1, y, self.TRACK_W, self.TRACK_H)
        on, enabled = self.isChecked(), self.isEnabled()
        if on:
            grad = QLinearGradient(track.topLeft(), track.topRight())
            grad.setColorAt(0, QColor("#7a2cff"))
            grad.setColorAt(1, QColor(theme.ACCENT if enabled else theme.BORDER))
            p.setBrush(grad)
            p.setPen(QPen(QColor(theme.ACCENT_HI if enabled else theme.BORDER), 1))
        else:
            p.setBrush(QColor(theme.SURFACE_2))
            p.setPen(QPen(QColor(theme.GLOW if enabled else theme.BORDER), 1))
        p.drawRoundedRect(track, self.TRACK_H / 2, self.TRACK_H / 2)
        d = self.TRACK_H - 6
        knob_x = track.right() - d - 3 if on else track.left() + 3
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("white" if on else theme.MUTED) if enabled else QColor("#4f4566"))
        p.drawEllipse(QRectF(knob_x, y + 3, d, d))
        p.setPen(QColor(theme.TEXT if enabled else theme.MUTED))
        text_rect = self.rect().adjusted(self.TRACK_W + self.GAP, 0, 0, 0)
        p.drawText(text_rect, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, self.text())


class StatusChip(QWidget):
    """Coloured dot with a label: ok / warn / off / live."""

    COLORS = {"ok": theme.OK, "warn": theme.WARN, "off": "#4a5060", "live": theme.LIVE, "busy": theme.ACCENT}

    def __init__(self, text: str, state: str = "off", parent: QWidget | None = None):
        super().__init__(parent)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(8)
        self.dot = QLabel()
        self.dot.setFixedSize(10, 10)
        self.text = QLabel(text)
        row.addWidget(self.dot)
        row.addWidget(self.text, 1)
        self.set_state(state)

    def set_state(self, state: str, text: str | None = None) -> None:
        color = self.COLORS.get(state, self.COLORS["off"])
        self.dot.setStyleSheet(f"background:{color}; border-radius:5px;")
        if text is not None:
            self.text.setText(text)


class LevelMeter(QWidget):
    """Horizontal audio level bar fed with peak dBFS values."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self._db = -120.0
        self.setFixedHeight(8)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def set_db(self, db: float | None) -> None:
        self._db = -120.0 if db is None else float(db)
        self.update()

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect())
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(theme.BORDER))
        p.drawRoundedRect(r, 4, 4)
        frac = max(0.0, min(1.0, (self._db + 60.0) / 60.0))
        if frac > 0:
            color = theme.CYAN if self._db < -12 else theme.ACCENT if self._db < -3 else theme.LIVE
            p.setBrush(QColor(color))
            p.drawRoundedRect(QRectF(r.x(), r.y(), r.width() * frac, r.height()), 4, 4)


class PreviewView(QFrame):
    """Letterboxed live video with an overlay line for stats."""

    def __init__(self, placeholder: str, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("preview")
        self.setMinimumSize(QSize(480, 300))
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self._image: QImage | None = None
        self._placeholder = placeholder
        self._overlay = ""
        self._live = False

    def set_image(self, image: QImage | None) -> None:
        self._image = image
        self.update()

    def set_overlay(self, text: str, live: bool) -> None:
        self._overlay, self._live = text, live
        self.update()

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        area = self.rect().adjusted(2, 2, -2, -2)
        clip = QPainterPath()
        clip.addRoundedRect(QRectF(area), 11, 11)
        p.setClipPath(clip)
        if self._image is None or self._image.isNull():
            p.setPen(QColor(theme.MUTED))
            p.drawText(area, Qt.AlignmentFlag.AlignCenter, self._placeholder)
            return
        scaled = self._image.size().scaled(area.size(), Qt.AspectRatioMode.KeepAspectRatio)
        x = area.x() + (area.width() - scaled.width()) // 2
        y = area.y() + (area.height() - scaled.height()) // 2
        p.drawImage(QRectF(x, y, scaled.width(), scaled.height()), self._image)
        if self._overlay:
            font = QFont(self.font())
            font.setPointSize(9)
            font.setBold(True)
            p.setFont(font)
            badge = QRectF(area.x() + 12, area.y() + 12, 12 + p.fontMetrics().horizontalAdvance(self._overlay) + 20, 24)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(0, 0, 0, 170))
            p.drawRoundedRect(badge, 12, 12)
            p.setBrush(QColor(theme.LIVE if self._live else theme.MUTED))
            p.drawEllipse(QRectF(badge.x() + 10, badge.y() + 8, 8, 8))
            p.setPen(QColor(theme.TEXT))
            p.drawText(badge.adjusted(24, 0, -8, 0), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, self._overlay)


def rounded_thumbnail(path: str, size: int) -> QPixmap | None:
    image = QImage(path)
    if image.isNull():
        return None
    side = min(image.width(), image.height())
    image = image.copy((image.width() - side) // 2, (image.height() - side) // 2, side, side)
    image = image.scaled(size, size, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
    out = QPixmap(size, size)
    out.fill(Qt.GlobalColor.transparent)
    p = QPainter(out)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    clip = QPainterPath()
    clip.addRoundedRect(QRectF(0, 0, size, size), 12, 12)
    p.setClipPath(clip)
    p.drawImage(0, 0, image)
    p.end()
    return out


def page_header(title: str, subtitle: str) -> QWidget:
    w = QWidget()
    col = QVBoxLayout(w)
    col.setContentsMargins(0, 0, 0, 8)
    col.setSpacing(2)
    t = QLabel(title)
    t.setObjectName("pageTitle")
    s = QLabel(subtitle)
    s.setObjectName("pageSubtitle")
    s.setWordWrap(True)
    col.addWidget(t)
    col.addWidget(s)
    return w
