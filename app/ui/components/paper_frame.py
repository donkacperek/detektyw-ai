from __future__ import annotations

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QFrame

from app.ui.images import draw_cover


class PaperFrame(QFrame):
    """A subdued, photo-textured archival sheet with a clipped paper edge."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("evidenceSheet")
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt override
        del event
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        bounds = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        clip = QPainterPath()
        clip.addRoundedRect(bounds, 5, 5)
        painter.save()
        painter.setClipPath(clip)
        painter.fillPath(clip, QColor("#d8cfbd"))
        painter.setOpacity(0.19)
        draw_cover(painter, "paper-texture.jpg", bounds)
        painter.setOpacity(1.0)
        painter.fillPath(clip, QColor(218, 208, 189, 122))
        painter.restore()

        painter.setPen(QPen(QColor("#aa9b83"), 1))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(bounds, 5, 5)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#983a35"))
        painter.drawRoundedRect(QRectF(0, 0, 4, self.height()), 2, 2)
