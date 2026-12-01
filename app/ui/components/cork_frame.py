from __future__ import annotations

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QFrame, QVBoxLayout, QWidget


class CorkFrame(QFrame):
    """A quiet, rounded surround for an investigation surface."""

    def __init__(self, surface: QWidget, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("corkFrame")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setMinimumSize(380, 300)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(1, 1, 1, 1)
        layout.setSpacing(0)
        layout.addWidget(surface, 1)

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt override
        del event
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        bounds = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        path = QPainterPath()
        path.addRoundedRect(bounds, 12, 12)
        painter.fillPath(path, QColor("#14110f"))
        painter.setPen(QPen(QColor("#262627"), 1))
        painter.drawPath(path)
