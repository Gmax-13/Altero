"""Altero's app icon, drawn in code: a neon split-face 'A' mark."""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap

from altero.ui import theme


def _render(size: int) -> QPixmap:
    pix = QPixmap(size, size)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    s = size / 64.0

    bg = QPainterPath()
    bg.addRoundedRect(QRectF(2 * s, 2 * s, 60 * s, 60 * s), 14 * s, 14 * s)
    grad = QLinearGradient(0, 0, size, size)
    grad.setColorAt(0, QColor("#1d0b3a"))
    grad.setColorAt(1, QColor(theme.BG))
    p.fillPath(bg, grad)
    p.setPen(QPen(QColor(theme.GLOW), 1.5 * s))
    p.drawPath(bg)

    stroke = QLinearGradient(0, 0, size, 0)
    stroke.setColorAt(0, QColor(theme.ACCENT))
    stroke.setColorAt(1, QColor(theme.CYAN))
    pen = QPen(stroke, 5 * s, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    a = QPainterPath(QPointF(16 * s, 50 * s))
    a.lineTo(32 * s, 13 * s)
    a.lineTo(48 * s, 50 * s)
    p.drawPath(a)
    p.setPen(QPen(QColor(theme.LIVE), 5 * s, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    p.drawLine(QPointF(22.5 * s, 37 * s), QPointF(41.5 * s, 37 * s))
    p.end()
    return pix


def app_icon() -> QIcon:
    icon = QIcon()
    for size in (16, 24, 32, 48, 64, 128, 256):
        icon.addPixmap(_render(size))
    return icon
