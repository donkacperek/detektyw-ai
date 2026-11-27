from __future__ import annotations

import json
import math
from collections import defaultdict
from uuid import UUID

from PySide6.QtCore import QPointF, QPropertyAnimation, QRectF, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient
from PySide6.QtWidgets import QFrame, QGraphicsObject, QGraphicsScene, QGraphicsView, QStyleOptionGraphicsItem, QWidget

from app.services.cases.queries import CaseSummary


LANES = (
    ("SPRAWY POCZĄTKUJĄCE", "01 — 02", 0x1),
    ("SPRAWY ŚREDNIOZAAWANSOWANE", "03", 0x2),
    ("SPRAWY ZAAWANSOWANE", "04", 0x3),
    ("SPRAWY EKSPERCKIE", "05", 0x4),
)
CARD_W, CARD_H, LANE_W, ROW_H = 330.0, 226.0, 432.0, 256.0


def _lane_for(difficulty: int) -> int:
    if difficulty <= 2:
        return 0
    return min(3, difficulty - 2)


class CaseBoardItem(QGraphicsObject):
    activated = Signal(object)
    position_committed = Signal(str, float, float)

    def __init__(self, case: CaseSummary, tilt: float = 0.0) -> None:
        super().__init__()
        self.case = case
        self._press_scene_pos: QPointF | None = None
        self.setFlags(
            QGraphicsObject.GraphicsItemFlag.ItemIsMovable
            | QGraphicsObject.GraphicsItemFlag.ItemIsSelectable
            | QGraphicsObject.GraphicsItemFlag.ItemSendsGeometryChanges
        )
        self.setAcceptHoverEvents(True)
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self._scale_animation = QPropertyAnimation(self, b"scale", self)
        self.setTransformOriginPoint(QPointF(CARD_W / 2, 8))
        self.setRotation(tilt)
        self.setToolTip(f"{case.case_code} · {case.title} · trudność {case.difficulty}/5")

    def boundingRect(self) -> QRectF:  # noqa: N802 - Qt override
        return QRectF(-4, -4, CARD_W + 8, CARD_H + 8)

    def paint(
        self,
        painter: QPainter,
        option: QStyleOptionGraphicsItem,
        widget: QWidget | None = None,
    ) -> None:
        del option, widget
        rect = QRectF(2, 5, CARD_W, CARD_H)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        shadow = QPainterPath()
        shadow.addRoundedRect(rect.translated(2, 6), 2, 2)
        painter.fillPath(shadow, QColor(0, 0, 0, 105))

        paper = QLinearGradient(rect.topLeft(), rect.bottomRight())
        paper.setColorAt(0, QColor("#e1d8c6"))
        paper.setColorAt(0.52, QColor("#d8cfbd"))
        paper.setColorAt(1, QColor("#c9bfac"))
        painter.setPen(QPen(QColor("#b4aa98"), 1))
        painter.setBrush(paper)
        painter.drawRoundedRect(rect, 2, 2)

        # A restrained, deterministic paper grain, painted locally at card scale.
        painter.setPen(Qt.PenStyle.NoPen)
        for index in range(92):
            x = 12 + ((index * 71 + self.case.difficulty * 19) % 308)
            y = 15 + ((index * 43 + self.case.difficulty * 11) % 197)
            painter.setBrush(QColor(67, 55, 39, 12 + index % 10))
            painter.drawRect(QRectF(x, y, 1.2, 1))

        # Pin, metal rim and a tiny warm highlight.
        pin = QPointF(CARD_W / 2 + 2, 8)
        painter.setPen(QPen(QColor(35, 28, 25, 110), 1))
        painter.setBrush(QColor("#763534"))
        painter.drawEllipse(pin + QPointF(1.2, 1.8), 6.0, 6.0)
        painter.setPen(QPen(QColor("#c8a77d"), 1))
        painter.setBrush(QColor("#9e3434"))
        painter.drawEllipse(pin, 5.5, 5.5)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#e0bda0"))
        painter.drawEllipse(pin + QPointF(-1.5, -1.5), 1.3, 1.3)

        painter.setPen(QColor("#716a5e"))
        painter.setFont(QFont("Consolas", 8, QFont.Weight.Bold))
        painter.drawText(QRectF(18, 22, 205, 18), Qt.AlignmentFlag.AlignLeft, f"AKTA  /  {self.case.case_code}")
        status = {
            "active": "W TOKU", "solved": "ZAMKNIĘTA", "archived": "NIEROZWIĄZANA",
            "available": "DO PODJĘCIA",
        }.get(self.case.status, self.case.status.upper())
        stamp = QColor("#8b302e") if self.case.status == "active" else QColor("#676157")
        painter.save()
        painter.translate(CARD_W - 80, 41)
        painter.rotate(-7)
        painter.setPen(QPen(QColor(stamp.red(), stamp.green(), stamp.blue(), 190), 1.2))
        painter.setFont(QFont("Consolas", 7, QFont.Weight.Bold))
        painter.drawRect(QRectF(-4, -10, 74, 17))
        painter.drawText(QRectF(-2, -9, 70, 15), Qt.AlignmentFlag.AlignCenter, status[:17])
        painter.restore()

        painter.setPen(QColor("#2a2825"))
        title_font = QFont("DM Serif Display", 15)
        painter.setFont(title_font)
        title_rect = QRectF(20, 54, CARD_W - 40, 48)
        title_path = QPainterPath()
        title_path.addText(QPointF(20, 73), title_font, self.case.title[:42])
        painter.save()
        painter.setClipRect(title_rect)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#2a2825"))
        painter.drawPath(title_path)
        painter.restore()

        painter.setPen(QColor("#5e594f"))
        synopsis_font = QFont("DM Sans", 9)
        painter.setFont(synopsis_font)
        metrics = painter.fontMetrics()
        words = self.case.synopsis.split()
        lines: list[str] = []
        current = ""
        index = 0
        width = int(CARD_W - 40)
        while index < len(words):
            candidate = f"{current} {words[index]}".strip()
            if not current or metrics.horizontalAdvance(candidate) <= width:
                current = candidate
                index += 1
                continue
            lines.append(current)
            if len(lines) == 2:
                remainder = " ".join([words[index], *words[index + 1 :]])
                lines.append(metrics.elidedText(remainder, Qt.TextElideMode.ElideRight, width))
                current = ""
                break
            current = words[index]
            index += 1
        if current and len(lines) < 3:
            lines.append(current)
        for line_index, line in enumerate(lines[:3]):
            painter.drawText(QPointF(20, 117 + line_index * metrics.lineSpacing()), line)

        painter.setPen(QPen(QColor("#a59a87"), 1))
        painter.drawLine(QPointF(20, 177), QPointF(CARD_W - 20, 177))
        painter.setPen(QColor("#5c554a"))
        painter.setFont(QFont("Consolas", 8))
        painter.drawText(QRectF(20, 186, 178, 16), Qt.AlignmentFlag.AlignLeft, f"TRUDNOŚĆ  {self.case.difficulty}/5")
        duration = f"{self.case.estimated_minutes} MIN" if self.case.estimated_minutes else "CZAS NIEZNANY"
        painter.drawText(QRectF(186, 186, 122, 16), Qt.AlignmentFlag.AlignRight, duration)
        painter.setPen(QColor("#913b35"))
        painter.setFont(QFont("DM Sans", 8, QFont.Weight.Bold))
        painter.drawText(QRectF(20, 204, CARD_W - 40, 14), Qt.AlignmentFlag.AlignRight, "OTWÓRZ TECZKĘ  →")

        if self.isSelected():
            painter.setPen(QPen(QColor("#c2a77b"), 1.5))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(rect.adjusted(-2, -2, 2, 2), 3, 3)

    def hoverEnterEvent(self, event) -> None:  # noqa: N802 - Qt override
        self.setZValue(100)
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self._animate_scale(1.025)
        super().hoverEnterEvent(event)

    def hoverLeaveEvent(self, event) -> None:  # noqa: N802 - Qt override
        self.setZValue(1)
        self._animate_scale(1.0)
        super().hoverLeaveEvent(event)

    def _animate_scale(self, target: float) -> None:
        from PySide6.QtCore import QSettings

        self._scale_animation.stop()
        self._scale_animation.setDuration(0 if QSettings().value("accessibility/reduce-motion", False, type=bool) else 140)
        self._scale_animation.setStartValue(self.scale())
        self._scale_animation.setEndValue(target)
        self._scale_animation.start()

    def mousePressEvent(self, event) -> None:  # noqa: N802 - Qt override
        self._press_scene_pos = event.scenePos()
        self.setCursor(Qt.CursorShape.ClosedHandCursor)
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802 - Qt override
        super().mouseReleaseEvent(event)
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        if self._press_scene_pos is not None and (event.scenePos() - self._press_scene_pos).manhattanLength() < 8:
            self.activated.emit(self.case.id)
        self._press_scene_pos = None
        self.position_committed.emit(str(self.case.id), self.pos().x(), self.pos().y())


class CaseBoardView(QGraphicsView):
    case_opened = Signal(object)
    zoom_changed = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        self.board_scene = QGraphicsScene()
        super().__init__(self.board_scene, parent)
        self._items: list[CaseBoardItem] = []
        self._saved_positions = self._read_positions()
        self.setObjectName("caseBoard")
        self.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        self.setViewportUpdateMode(QGraphicsView.ViewportUpdateMode.BoundingRectViewportUpdate)
        self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setResizeAnchor(QGraphicsView.ViewportAnchor.AnchorViewCenter)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setBackgroundBrush(QColor("#45372c"))

    @staticmethod
    def _read_positions() -> dict[str, list[float]]:
        from PySide6.QtCore import QSettings

        settings = QSettings()
        try:
            value = json.loads(settings.value("case-board/positions", "{}"))
            return value if isinstance(value, dict) else {}
        except (TypeError, ValueError):
            return {}

    def _save_position(self, case_id: str, x: float, y: float) -> None:
        from PySide6.QtCore import QSettings

        self._saved_positions[case_id] = [round(x, 1), round(y, 1)]
        QSettings().setValue("case-board/positions", json.dumps(self._saved_positions))

    def populate(self, cases: list[CaseSummary]) -> None:
        from PySide6.QtCore import QSettings

        self.board_scene.clear()
        self._items.clear()
        groups: dict[int, list[CaseSummary]] = defaultdict(list)
        for case in sorted(cases, key=lambda item: (item.difficulty, item.case_code)):
            groups[_lane_for(case.difficulty)].append(case)

        max_rows = max((len(items) for items in groups.values()), default=1)
        scene_height = max(670.0, 195.0 + max_rows * ROW_H)
        self.board_scene.setSceneRect(0, 0, LANE_W * 4, scene_height)
        self._paint_board(scene_height)

        added_default_position = False
        for lane_index, (title, subtitle, _color) in enumerate(LANES):
            x = lane_index * LANE_W
            self._paint_lane_header(x, title, subtitle, lane_index)
            for row, case in enumerate(groups[lane_index]):
                item = CaseBoardItem(case, self._tilt(case.id))
                self.board_scene.addItem(item)
                key = str(case.id)
                stored = self._saved_positions.get(key)
                default = [x + 30 + (row % 2) * 20, 128 + row * ROW_H]
                try:
                    position = [float(stored[0]), float(stored[1])] if isinstance(stored, list) and len(stored) == 2 else default
                    if not all(math.isfinite(value) and 0 <= value <= 20000 for value in position):
                        position = default
                except (TypeError, ValueError):
                    position = default
                if stored is None:
                    self._saved_positions[key] = [round(position[0], 1), round(position[1], 1)]
                    added_default_position = True
                item.setPos(float(position[0]), float(position[1]))
                item.activated.connect(self.case_opened.emit)
                item.position_committed.connect(self._save_position)
                self._items.append(item)

        if added_default_position:
            QSettings().setValue("case-board/positions", json.dumps(self._saved_positions))
        self.setSceneRect(self.board_scene.sceneRect())

    @staticmethod
    def _tilt(case_id: UUID) -> float:
        stable = sum(case_id.bytes)
        return ((stable % 9) - 4) * 0.55

    def _paint_board(self, height: float) -> None:
        width = LANE_W * 4
        self.board_scene.setBackgroundBrush(QColor("#45372c"))
        # Four brass registration marks and low contrast rails organize the evidence wall.
        for lane in range(4):
            x = lane * LANE_W
            self.board_scene.addLine(x + 12, 105, x + LANE_W - 12, 105, QPen(QColor(213, 190, 151, 65), 1))
            if lane:
                self.board_scene.addLine(x, 0, x, height, QPen(QColor(25, 20, 17, 75), 1, Qt.PenStyle.DashLine))
        for row in range(1, max(1, math.ceil((height - 180) / ROW_H))):
            y = 180 + row * ROW_H
            self.board_scene.addLine(14, y, width - 14, y, QPen(QColor(29, 23, 19, 60), 1, Qt.PenStyle.DotLine))

        # A restrained red thread follows the difficulty progression.
        path = QPainterPath(QPointF(58, 116))
        for lane in range(4):
            x = lane * LANE_W + LANE_W / 2
            path.lineTo(x, 116 if lane % 2 == 0 else 122)
        self.board_scene.addPath(path, QPen(QColor(158, 52, 52, 145), 2.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        for lane in range(4):
            x = lane * LANE_W + LANE_W / 2
            glow = QRadialGradient(QPointF(x, 118), 9)
            glow.setColorAt(0, QColor("#d2aa82"))
            glow.setColorAt(1, QColor("#9e3434"))
            self.board_scene.addEllipse(x - 5, 113, 10, 10, QPen(QColor("#b78d6b"), 1), QBrush(glow))

    def _paint_lane_header(self, x: float, title: str, subtitle: str, lane: int) -> None:
        title_item = self.board_scene.addText(title, QFont("Consolas", 9, QFont.Weight.Bold))
        title_item.setDefaultTextColor(QColor("#ded0b8"))
        title_item.setPos(x + 20, 28)
        subtitle_item = self.board_scene.addText(subtitle, QFont("Consolas", 8))
        subtitle_item.setDefaultTextColor(QColor("#b09b7f"))
        subtitle_item.setPos(x + 20, 53)
        marker = QColor("#9e3434") if lane >= 2 else QColor("#c2a77b")
        self.board_scene.addEllipse(x + LANE_W - 34, 31, 7, 7, QPen(Qt.PenStyle.NoPen), QBrush(marker))

    def wheelEvent(self, event) -> None:  # noqa: N802 - Qt override
        factor = 1.12 if event.angleDelta().y() > 0 else 1 / 1.12
        current = self.transform().m11()
        if 0.48 <= current * factor <= 1.55:
            self.scale(factor, factor)
            self.zoom_changed.emit(f"{round(current * factor * 100)}%")
        event.accept()

    def reset_zoom(self) -> None:
        self.resetTransform()
        self.zoom_changed.emit("100%")

    def drawBackground(self, painter: QPainter, rect: QRectF) -> None:  # noqa: N802 - Qt override
        painter.fillRect(rect, QColor("#45372c"))
        painter.setPen(Qt.PenStyle.NoPen)
        left = math.floor(rect.left() / 32) * 32
        top = math.floor(rect.top() / 32) * 32
        for x in range(int(left), int(rect.right()) + 32, 32):
            for y in range(int(top), int(rect.bottom()) + 32, 32):
                seed = (x * 17 + y * 31) % 41
                painter.setBrush(QColor(24, 19, 16, 18 + seed))
                painter.drawEllipse(QPointF(x + seed % 9, y + (seed * 3) % 11), 1.0, 1.0)
