from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen, QRadialGradient
from PySide6.QtWidgets import QFrame

from app.ui.images import draw_cover


class PaperFrame(QFrame):
    """An archival sheet lit from the upper left, as if lying under a desk lamp."""

    def __init__(self, parent=None, *, stamp: str | None = None, stamp_at_top: bool = False) -> None:
        super().__init__(parent)
        # Rubber stamps are printed in capitals on real case papers.
        self.stamp = stamp
        self.stamp_at_top = stamp_at_top
        self.setObjectName("evidenceSheet")
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt override
        del event
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        bounds = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        clip = QPainterPath()
        clip.addRoundedRect(bounds, 3, 3)
        painter.save()
        painter.setClipPath(clip)
        painter.fillPath(clip, QColor("#dcd3c1"))
        painter.setOpacity(0.14)
        draw_cover(painter, "paper-texture.jpg", bounds)
        painter.setOpacity(1.0)

        lamp = QRadialGradient(QPointF(bounds.width() * 0.18, -bounds.height() * 0.1), max(bounds.width(), bounds.height()) * 0.95)
        lamp.setColorAt(0, QColor(250, 244, 230, 120))
        lamp.setColorAt(0.55, QColor(236, 227, 208, 0))
        lamp.setColorAt(1, QColor(120, 104, 80, 60))
        painter.fillPath(clip, lamp)
        painter.restore()

        painter.setPen(QPen(QColor(255, 250, 240, 40), 1))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(bounds, 3, 3)

        if self.stamp:
            self._paint_stamp(painter, bounds)

    def _paint_stamp(self, painter: QPainter, bounds: QRectF) -> None:
        font = QFont("Courier Prime", 15)
        font.setBold(True)
        font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 3)
        painter.setFont(font)
        text_width = painter.fontMetrics().horizontalAdvance(self.stamp) + 30
        box = QRectF(-text_width / 2, -20, text_width, 40)
        painter.save()
        if self.stamp_at_top:
            painter.translate(bounds.right() - text_width / 2 - 44, bounds.top() + 70)
        else:
            painter.translate(bounds.right() - text_width / 2 - 34, bounds.bottom() - 46)
        painter.rotate(-7)
        ink = QColor(168, 24, 30, 150)
        painter.setPen(QPen(ink, 2.4))
        painter.drawRoundedRect(box, 4, 4)
        painter.setPen(QPen(ink, 1))
        painter.drawRoundedRect(box.adjusted(4, 4, -4, -4), 2, 2)
        painter.drawText(box, Qt.AlignmentFlag.AlignCenter, self.stamp)
        painter.restore()
