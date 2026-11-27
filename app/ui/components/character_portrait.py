from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient
from PySide6.QtWidgets import QSizePolicy, QWidget


class CharacterPortrait(QWidget):
    """A local, original dossier illustration for fictional interviewees."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._name = ""
        self._kind = "suspect"
        self.setMinimumHeight(150)
        self.setMaximumHeight(178)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setAccessibleName("Portret postaci z akt sprawy")

    def set_identity(self, name: str, kind: str) -> None:
        self._name = name
        self._kind = kind
        self.setAccessibleName(f"Portret: {name}")
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt override
        del event
        width, height = max(1, self.width()), max(1, self.height())
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.scale(width / 220, height / 178)
        frame = QRectF(1, 1, 218, 176)
        gradient = QLinearGradient(frame.topLeft(), frame.bottomRight())
        gradient.setColorAt(0, QColor("#484038"))
        gradient.setColorAt(0.55, QColor("#252321"))
        gradient.setColorAt(1, QColor("#151617"))
        painter.fillRect(frame, gradient)

        glow = QRadialGradient(QPointF(117, 65), 92)
        glow.setColorAt(0, QColor(194, 167, 123, 60))
        glow.setColorAt(1, QColor(194, 167, 123, 0))
        painter.fillRect(frame, glow)

        # Film frame and understated mugshot registration marks.
        painter.setPen(QPen(QColor(215, 204, 183, 76), 1))
        painter.drawRect(QRectF(9, 9, 202, 160))
        painter.drawLine(QPointF(17, 21), QPointF(27, 21))
        painter.drawLine(QPointF(17, 21), QPointF(17, 31))
        painter.drawLine(QPointF(193, 157), QPointF(203, 157))
        painter.drawLine(QPointF(203, 147), QPointF(203, 157))

        seed = sum(self._name.encode("utf-8")) if self._name else 7
        skin = QColor("#b7a28b") if seed % 2 else QColor("#a18d79")
        jacket = QColor("#343332") if self._kind == "suspect" else QColor("#383a36")

        shoulders = QPainterPath()
        shoulders.moveTo(43, 169)
        shoulders.cubicTo(48, 124, 78, 116, 108, 116)
        shoulders.cubicTo(147, 115, 176, 127, 183, 169)
        shoulders.closeSubpath()
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(jacket)
        painter.drawPath(shoulders)

        shirt = QPainterPath()
        shirt.moveTo(91, 121)
        shirt.lineTo(112, 145)
        shirt.lineTo(133, 121)
        shirt.lineTo(125, 169)
        shirt.lineTo(99, 169)
        shirt.closeSubpath()
        painter.setBrush(QColor("#b8ad98"))
        painter.drawPath(shirt)
        painter.setBrush(QColor("#8e3732"))
        tie = QPainterPath()
        tie.moveTo(109, 139)
        tie.lineTo(115, 139)
        tie.lineTo(119, 164)
        tie.lineTo(112, 171)
        tie.lineTo(105, 164)
        tie.closeSubpath()
        painter.drawPath(tie)

        neck = QRectF(99, 103, 29, 35)
        painter.setBrush(skin)
        painter.drawRect(neck)
        face = QPainterPath()
        face.moveTo(82, 59)
        face.cubicTo(83, 33, 99, 24, 114, 25)
        face.cubicTo(137, 25, 147, 42, 143, 72)
        face.cubicTo(140, 96, 130, 112, 113, 114)
        face.cubicTo(95, 111, 84, 94, 82, 59)
        face.closeSubpath()
        painter.setBrush(skin)
        painter.drawPath(face)

        hair = QColor("#282321") if seed % 3 else QColor("#38302a")
        cap = QPainterPath()
        cap.moveTo(80, 68)
        cap.cubicTo(73, 41, 87, 19, 111, 19)
        cap.cubicTo(137, 17, 150, 34, 146, 65)
        cap.lineTo(138, 54)
        cap.cubicTo(121, 57, 109, 48, 99, 43)
        cap.cubicTo(96, 58, 89, 63, 80, 68)
        cap.closeSubpath()
        painter.setBrush(hair)
        painter.drawPath(cap)

        painter.setPen(QPen(QColor("#302a25"), 2))
        eye_y = 69 + seed % 3
        painter.drawLine(QPointF(93, eye_y), QPointF(102, eye_y))
        painter.drawLine(QPointF(123, eye_y), QPointF(132, eye_y))
        painter.setPen(QPen(QColor("#77685a"), 1.4))
        painter.drawLine(QPointF(113, 71), QPointF(109, 87))
        painter.drawLine(QPointF(109, 87), QPointF(116, 89))
        painter.drawLine(QPointF(105, 99), QPointF(120, 99))

        # Fine grain stays clipped to the portrait frame.
        painter.setClipRect(frame)
        painter.setPen(Qt.PenStyle.NoPen)
        for index in range(135):
            x = (index * 47 + seed) % 218
            y = (index * 73 + seed * 3) % 178
            painter.setBrush(QColor(234, 221, 199, 18 + index % 12))
            painter.drawRect(QRectF(x, y, 1, 1))
        painter.end()
