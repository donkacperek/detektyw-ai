from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen, QRadialGradient
from PySide6.QtWidgets import QSizePolicy, QWidget

from app.ui.styles.tokens import DISPLAY_FONT_FAMILY


class CharacterPortrait(QWidget):
    """A dossier card for a fictional interviewee: serif initials under lamplight.

    The case files hold no photographs of people, so the card shows a monogram
    rather than an invented face.
    """

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._name = ""
        self._kind = "suspect"
        self.setFixedHeight(168)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setAccessibleName("Karta postaci z akt sprawy")

    def set_identity(self, name: str, kind: str) -> None:
        self._name = name
        self._kind = kind
        self.setAccessibleName(f"Karta postaci: {name}")
        self.update()

    def _initials(self) -> str:
        parts = [part for part in self._name.split() if part[:1].isalpha()]
        return "".join(part[0].upper() for part in parts[:2]) or "?"

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt override
        del event
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        bounds = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        card = QPainterPath()
        card.addRoundedRect(bounds, 12, 12)
        painter.fillPath(card, QColor("#141415"))

        lamp = QRadialGradient(QPointF(bounds.width() * 0.3, 0), bounds.width() * 0.95)
        lamp.setColorAt(0, QColor(192, 38, 45, 52))
        lamp.setColorAt(1, QColor(192, 38, 45, 0))
        painter.fillPath(card, lamp)

        painter.setPen(QPen(QColor("#262627"), 1))
        painter.drawPath(card)

        font = QFont(DISPLAY_FONT_FAMILY)
        font.setPixelSize(int(min(bounds.height() * 0.46, bounds.width() * 0.36)))
        painter.setFont(font)
        painter.setPen(QColor("#ece8e3"))
        painter.drawText(bounds.adjusted(0, -6, 0, -6), Qt.AlignmentFlag.AlignCenter, self._initials())

        accent = QColor("#c0262d") if self._kind == "suspect" else QColor("#8a8580")
        painter.setPen(QPen(accent, 1.5))
        y = bounds.bottom() - 26
        painter.drawLine(QPointF(bounds.center().x() - 14, y), QPointF(bounds.center().x() + 14, y))
        painter.end()
