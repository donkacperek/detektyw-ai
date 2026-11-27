from __future__ import annotations

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QFrame, QVBoxLayout, QWidget

from app.ui.images import draw_cover


class CorkFrame(QFrame):
    """A photograph-backed dark-oak surround for an investigation surface."""

    def __init__(self, surface: QWidget, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("corkFrame")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setMinimumSize(380, 300)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(11, 11, 11, 11)
        layout.setSpacing(0)
        layout.addWidget(surface, 1)

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt override
        del event
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        bounds = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        draw_cover(
            painter,
            "dark-wood.jpg",
            bounds,
            tint=QColor(17, 11, 8, 94),
            corner_radius=8,
        )

        painter.setPen(QPen(QColor(210, 174, 124, 105), 1))
        painter.drawRoundedRect(bounds.adjusted(1.5, 1.5, -1.5, -1.5), 7, 7)
        painter.setPen(QPen(QColor(12, 8, 6, 190), 2))
        painter.drawRoundedRect(bounds.adjusted(4, 4, -4, -4), 5, 5)
        painter.setPen(QPen(QColor(225, 189, 142, 54), 1))
        painter.drawRoundedRect(bounds.adjusted(7, 7, -7, -7), 4, 4)
