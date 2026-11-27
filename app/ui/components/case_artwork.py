from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QRadialGradient,
)
from PySide6.QtWidgets import QSizePolicy, QWidget


class CaseArtwork(QWidget):
    """Original vector-like cover art for the fictional missing recording case."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumHeight(190)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setAccessibleName("Ilustracja studia nagrań w sprawie Cisza przed północą")

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt override
        del event
        width = max(1, self.width())
        height = max(1, self.height())
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.scale(width / 1000.0, height / 560.0)

        background = QLinearGradient(QPointF(0, 0), QPointF(1000, 560))
        background.setColorAt(0.0, QColor("#253347"))
        background.setColorAt(0.48, QColor("#162336"))
        background.setColorAt(1.0, QColor("#0c1421"))
        painter.fillRect(QRectF(0, 0, 1000, 560), background)

        glow = QRadialGradient(QPointF(790, 150), 470)
        glow.setColorAt(0.0, QColor(200, 86, 58, 100))
        glow.setColorAt(0.34, QColor(128, 63, 55, 38))
        glow.setColorAt(1.0, QColor(20, 28, 41, 0))
        painter.fillRect(QRectF(0, 0, 1000, 560), glow)

        self._draw_studio_window(painter)
        self._draw_light_cone(painter)
        self._draw_console(painter)
        self._draw_recording_deck(painter)
        self._draw_grain(painter)

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#e4553f"))
        painter.drawRect(QRectF(0, 548, 1000, 12))
        painter.setBrush(QColor(255, 224, 188, 75))
        painter.drawRect(QRectF(0, 548, 310, 2))
        painter.end()

    @staticmethod
    def _draw_studio_window(painter: QPainter) -> None:
        window = QRectF(44, 68, 360, 326)
        painter.setPen(QPen(QColor("#35465b"), 8))
        painter.setBrush(QColor("#111c2a"))
        painter.drawRoundedRect(window, 3, 3)
        painter.setPen(Qt.PenStyle.NoPen)
        city = QLinearGradient(window.topLeft(), window.bottomRight())
        city.setColorAt(0, QColor("#526478"))
        city.setColorAt(0.42, QColor("#28394b"))
        city.setColorAt(1, QColor("#152233"))
        painter.setBrush(city)
        painter.drawRect(window.adjusted(7, 7, -7, -7))

        skyline = QPainterPath()
        skyline.moveTo(52, 300)
        skyline.lineTo(92, 259)
        skyline.lineTo(129, 284)
        skyline.lineTo(174, 219)
        skyline.lineTo(226, 275)
        skyline.lineTo(269, 238)
        skyline.lineTo(333, 286)
        skyline.lineTo(397, 253)
        skyline.lineTo(397, 388)
        skyline.lineTo(52, 388)
        skyline.closeSubpath()
        painter.fillPath(skyline, QColor(12, 22, 35, 190))

        painter.setPen(QPen(QColor("#617086"), 7))
        painter.drawLine(QPointF(222, 74), QPointF(222, 390))
        painter.drawLine(QPointF(48, 228), QPointF(400, 228))
        painter.setPen(QPen(QColor(226, 146, 92, 175), 3))
        for x, y in ((101, 324), (145, 304), (287, 313), (355, 335), (310, 277)):
            painter.drawPoint(QPointF(x, y))

    @staticmethod
    def _draw_light_cone(painter: QPainter) -> None:
        cone = QPainterPath()
        cone.moveTo(726, 0)
        cone.lineTo(850, 0)
        cone.lineTo(690, 345)
        cone.lineTo(520, 345)
        cone.closeSubpath()
        painter.fillPath(cone, QColor(210, 117, 69, 22))

        painter.setPen(QPen(QColor(223, 176, 132, 150), 2))
        painter.drawLine(QPointF(776, 0), QPointF(776, 76))
        shade = QPainterPath()
        shade.moveTo(723, 76)
        shade.quadTo(775, 118, 829, 76)
        shade.lineTo(806, 100)
        shade.quadTo(775, 116, 745, 100)
        shade.closeSubpath()
        painter.fillPath(shade, QColor("#b36b4a"))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QRadialGradient(QPointF(776, 111), 86))
        bulb = QRadialGradient(QPointF(776, 111), 86)
        bulb.setColorAt(0, QColor(255, 206, 143, 195))
        bulb.setColorAt(0.17, QColor(255, 173, 109, 100))
        bulb.setColorAt(1, QColor(255, 173, 109, 0))
        painter.setBrush(bulb)
        painter.drawEllipse(QPointF(776, 111), 86, 86)
        painter.setBrush(QColor("#f7c48d"))
        painter.drawEllipse(QPointF(776, 104), 7, 7)

    @staticmethod
    def _draw_console(painter: QPainter) -> None:
        board = QRectF(32, 420, 936, 108)
        gradient = QLinearGradient(board.topLeft(), board.bottomRight())
        gradient.setColorAt(0, QColor("#273449"))
        gradient.setColorAt(1, QColor("#131e2d"))
        painter.setPen(QPen(QColor("#435064"), 2))
        painter.setBrush(gradient)
        painter.drawRoundedRect(board, 4, 4)
        painter.setPen(QPen(QColor("#5d6a7d"), 1))
        for index in range(19):
            x = 54 + index * 17
            meter_height = 12 + ((index * 23) % 38)
            painter.setPen(QPen(QColor("#9c765d" if index % 4 == 0 else "#69788b"), 3))
            painter.drawLine(QPointF(x, 505), QPointF(x, 505 - meter_height))
        painter.setPen(QPen(QColor("#263447"), 1))
        for y in (448, 469, 490, 511):
            painter.drawLine(QPointF(420, y), QPointF(945, y))
        painter.setPen(QPen(QColor("#e4553f"), 2))
        waveform = QPainterPath()
        waveform.moveTo(433, 483)
        for index, x in enumerate(range(434, 943, 14)):
            y = 483 + ((index * 13) % 16) - 8
            waveform.lineTo(x, y)
        painter.drawPath(waveform)

    @staticmethod
    def _draw_recording_deck(painter: QPainter) -> None:
        case = QRectF(330, 182, 590, 278)
        chassis = QLinearGradient(case.topLeft(), case.bottomRight())
        chassis.setColorAt(0, QColor("#38485a"))
        chassis.setColorAt(0.25, QColor("#202e3f"))
        chassis.setColorAt(1, QColor("#0e1724"))
        painter.setPen(QPen(QColor("#718096"), 3))
        painter.setBrush(chassis)
        painter.drawRoundedRect(case, 8, 8)
        painter.setPen(QPen(QColor(226, 233, 240, 48), 1))
        painter.drawLine(QPointF(348, 193), QPointF(902, 193))

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#121c29"))
        painter.drawRoundedRect(QRectF(354, 207, 535, 212), 5, 5)
        CaseArtwork._draw_reel(painter, QPointF(505, 310), 80)
        CaseArtwork._draw_reel(painter, QPointF(739, 310), 80)

        tape = QPainterPath()
        tape.moveTo(564, 276)
        tape.cubicTo(610, 249, 633, 251, 680, 277)
        tape.lineTo(680, 345)
        tape.cubicTo(631, 369, 610, 370, 563, 344)
        painter.setPen(QPen(QColor("#d8ad73"), 4))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(tape)

        painter.setPen(QPen(QColor("#f3c88f"), 3))
        painter.drawLine(QPointF(380, 228), QPointF(424, 228))
        painter.setPen(QPen(QColor("#8797a9"), 2))
        painter.drawLine(QPointF(380, 240), QPointF(449, 240))
        painter.setPen(Qt.PenStyle.NoPen)
        for index, color in enumerate(("#e4553f", "#d1aa73", "#7796a8")):
            painter.setBrush(QColor(color))
            painter.drawEllipse(QPointF(858 + index * 13, 225), 3, 3)

        painter.setPen(QPen(QColor("#718096"), 2))
        painter.setBrush(QColor("#202d3d"))
        for index in range(4):
            painter.drawEllipse(QPointF(397 + index * 30, 397), 8, 8)
        painter.setBrush(QColor("#e4553f"))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(QPointF(532, 397), 5, 5)

    @staticmethod
    def _draw_reel(painter: QPainter, center: QPointF, radius: float) -> None:
        painter.setPen(QPen(QColor("#bb916b"), 3))
        painter.setBrush(QColor("#121a24"))
        painter.drawEllipse(center, radius, radius)
        painter.setPen(QPen(QColor("#718092"), 4))
        painter.setBrush(QColor("#253446"))
        painter.drawEllipse(center, radius - 11, radius - 11)
        painter.setPen(QPen(QColor("#a98a6d"), 2))
        painter.setBrush(QColor("#111b27"))
        painter.drawEllipse(center, 24, 24)
        painter.setPen(QPen(QColor(194, 164, 133, 185), 2))
        for angle in range(0, 360, 60):
            radians = math.radians(angle)
            painter.drawLine(
                QPointF(center.x() + 30 * math.cos(radians), center.y() + 30 * math.sin(radians)),
                QPointF(center.x() + (radius - 22) * math.cos(radians), center.y() + (radius - 22) * math.sin(radians)),
            )
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#d0ab7d"))
        painter.drawEllipse(center, 5, 5)

    @staticmethod
    def _draw_grain(painter: QPainter) -> None:
        painter.setPen(Qt.PenStyle.NoPen)
        for index in range(330):
            x = (index * 83 + 29) % 1000
            y = (index * 137 + 41) % 540
            alpha = 16 + (index % 4) * 4
            painter.setBrush(QColor(235, 224, 207, alpha))
            if index % 5 == 0:
                painter.drawRect(QRectF(x, y, 2, 1))
            else:
                painter.drawRect(QRectF(x, y, 1, 1))
