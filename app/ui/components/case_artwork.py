from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QSizePolicy, QWidget

from app.ui.images import draw_cover


class CaseArtwork(QWidget):
    """A locally stored archival photograph with a restrained film treatment."""

    def __init__(
        self,
        parent: QWidget | None = None,
        *,
        image_name: str = "radio-studio.jpg",
        tint_alpha: int = 50,
    ) -> None:
        super().__init__(parent)
        self.image_name = image_name
        self.tint_alpha = max(0, min(255, tint_alpha))
        self.setMinimumSize(220, 170)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setAccessibleName("Fotografia z archiwum sprawy")

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt override
        del event
        width, height = max(1, self.width()), max(1, self.height())
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        bounds = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        clip = QPainterPath()
        clip.addRoundedRect(bounds, 5, 5)
        painter.save()
        painter.setClipPath(clip)
        draw_cover(
            painter,
            self.image_name,
            bounds,
            tint=QColor(14, 12, 11, self.tint_alpha),
            corner_radius=5,
        )

        shade = QLinearGradient(0, 0, 0, height)
        shade.setColorAt(0, QColor(10, 11, 12, 44))
        shade.setColorAt(0.55, QColor(12, 10, 9, 0))
        shade.setColorAt(1, QColor(9, 8, 8, 112))
        painter.fillRect(bounds, shade)

        # A quiet film-frame edge and two registration marks give the photograph
        # the feel of an item filed with the case, without covering its subject.
        painter.setPen(QPen(QColor(233, 219, 193, 76), 1))
        painter.drawRoundedRect(bounds.adjusted(7, 7, -7, -7), 3, 3)
        mark = 12.0
        for x, sx in ((10.0, 1.0), (width - 10.0, -1.0)):
            for y, sy in ((10.0, 1.0), (height - 10.0, -1.0)):
                painter.drawLine(QPointF(x, y), QPointF(x + mark * sx, y))
                painter.drawLine(QPointF(x, y), QPointF(x, y + mark * sy))
        painter.restore()

        painter.setPen(QPen(QColor(211, 175, 123, 115), 1))
        painter.drawRoundedRect(bounds, 5, 5)
        painter.end()
