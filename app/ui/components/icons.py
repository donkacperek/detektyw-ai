from __future__ import annotations

from PySide6.QtCore import QPointF, QSize, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap


def icon(name: str, color: str = "#8a8582", size: int = 20) -> QIcon:
    pixmap = QPixmap(QSize(size, size))
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(
        QPen(
            QColor(color),
            1.65,
            Qt.PenStyle.SolidLine,
            Qt.PenCapStyle.RoundCap,
            Qt.PenJoinStyle.RoundJoin,
        )
    )
    painter.setBrush(Qt.BrushStyle.NoBrush)
    draw = {
        "home": _home,
        "archive": _archive,
        "file": _file,
        "evidence": _evidence,
        "board": _board,
        "timeline": _timeline,
        "journal": _journal,
        "settings": _settings,
        "ranking": _ranking,
        "logout": _logout,
    }.get(name)
    if draw is not None:
        draw(painter)
    painter.end()
    return QIcon(pixmap)


def _home(p: QPainter) -> None:
    path = QPainterPath(QPointF(3, 10))
    path.lineTo(12, 3)
    path.lineTo(21, 10)
    path.lineTo(19.2, 11.6)
    path.lineTo(19.2, 20)
    path.lineTo(14.5, 20)
    path.lineTo(14.5, 14)
    path.lineTo(9.5, 14)
    path.lineTo(9.5, 20)
    path.lineTo(4.8, 20)
    path.lineTo(4.8, 11.6)
    path.closeSubpath()
    p.drawPath(path)


def _archive(p: QPainter) -> None:
    p.drawRoundedRect(3, 4, 18, 4, 1, 1)
    p.drawRoundedRect(5, 8, 14, 12, 1, 1)
    p.drawLine(9, 12, 15, 12)


def _file(p: QPainter) -> None:
    path = QPainterPath(QPointF(6, 3))
    path.lineTo(14, 3)
    path.lineTo(19, 8)
    path.lineTo(19, 21)
    path.lineTo(6, 21)
    path.closeSubpath()
    p.drawPath(path)
    p.drawLine(14, 3, 14, 8)
    p.drawLine(14, 8, 19, 8)
    p.drawLine(9, 12, 16, 12)
    p.drawLine(9, 16, 16, 16)


def _evidence(p: QPainter) -> None:
    p.drawEllipse(3, 3, 13, 13)
    p.drawLine(15, 15, 21, 21)
    p.drawLine(6.5, 9.5, 12.5, 9.5)
    p.drawLine(9.5, 6.5, 9.5, 12.5)


def _board(p: QPainter) -> None:
    p.drawRoundedRect(3, 3, 18, 18, 2, 2)
    p.drawRect(7, 7, 4, 4)
    p.drawLine(14, 8, 17, 8)
    p.drawLine(14, 11, 17, 11)
    p.drawLine(7, 15, 17, 15)
    p.drawLine(7, 18, 14, 18)


def _timeline(p: QPainter) -> None:
    p.drawLine(5, 3, 5, 21)
    p.drawLine(5, 5, 20, 5)
    p.drawLine(20, 5, 16, 10)
    p.drawLine(16, 10, 20, 15)
    p.drawLine(20, 15, 5, 15)
    p.drawLine(5, 19, 17, 19)
    p.drawEllipse(3.2, 4, 3.6, 3.6)
    p.drawEllipse(3.2, 13.2, 3.6, 3.6)


def _journal(p: QPainter) -> None:
    p.drawRoundedRect(5, 3, 14, 18, 1, 1)
    p.drawLine(8, 8, 16, 8)
    p.drawLine(8, 12, 16, 12)
    p.drawLine(8, 16, 14, 16)


def _settings(p: QPainter) -> None:
    p.drawEllipse(8, 8, 8, 8)
    p.drawEllipse(10.5, 10.5, 3, 3)
    for angle in range(0, 360, 45):
        from math import cos, radians, sin

        theta = radians(angle)
        p.drawLine(
            QPointF(12 + cos(theta) * 5.2, 12 + sin(theta) * 5.2),
            QPointF(12 + cos(theta) * 8.5, 12 + sin(theta) * 8.5),
        )


def _ranking(p: QPainter) -> None:
    # Three podium steps: second, first, third.
    p.drawRect(3, 12, 6, 8)
    p.drawRect(9, 7, 6, 13)
    p.drawRect(15, 14, 6, 6)
    p.drawLine(12, 3, 12, 5)


def _logout(p: QPainter) -> None:
    path = QPainterPath(QPointF(13, 4))
    path.lineTo(5, 4)
    path.lineTo(5, 20)
    path.lineTo(13, 20)
    p.drawPath(path)
    p.drawLine(10, 12, 20, 12)
    p.drawLine(16.5, 8.5, 20, 12)
    p.drawLine(16.5, 15.5, 20, 12)
