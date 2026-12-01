from __future__ import annotations

import json
import math
from collections import defaultdict
from uuid import UUID

from PySide6.QtCore import QPointF, QPropertyAnimation, QRectF, Qt, Signal
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QRadialGradient,
)
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QGraphicsItem,
    QGraphicsObject,
    QGraphicsScene,
    QGraphicsView,
    QMenu,
    QStyleOptionGraphicsItem,
    QWidget,
)

from app.services.cases.queries import CaseSummary
from app.ui.images import add_corkboard_surface, draw_cover


LANES = (
    ("AKTA WPROWADZAJĄCE", "POZIOM 01–02"),
    ("ŚLEDZTWA", "POZIOM 03"),
    ("TRUDNE SPRAWY", "POZIOM 04"),
    ("SPRAWY SPECJALNE", "POZIOM 05"),
)
CARD_W, CARD_H, LANE_W, ROW_H = 330.0, 226.0, 432.0, 256.0
SCENE_W = LANE_W * len(LANES)


def _lane_for(difficulty: int) -> int:
    return 0 if difficulty <= 2 else min(3, difficulty - 2)


class CaseBoardItem(QGraphicsObject):
    activated = Signal(object)
    position_committed = Signal(str, float, float)
    layer_committed = Signal(str, float)

    def __init__(self, case: CaseSummary, tilt: float = 0.0) -> None:
        super().__init__()
        self.case = case
        self._layer = 0.0
        self._press_screen_pos = None
        self._dragging = False
        self.setFlags(
            QGraphicsItem.GraphicsItemFlag.ItemIsMovable
            | QGraphicsItem.GraphicsItemFlag.ItemIsSelectable
            | QGraphicsItem.GraphicsItemFlag.ItemSendsGeometryChanges
        )
        self.setAcceptedMouseButtons(Qt.MouseButton.LeftButton | Qt.MouseButton.RightButton)
        self.setAcceptHoverEvents(True)
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self._scale_animation = QPropertyAnimation(self, b"scale", self)
        self.setTransformOriginPoint(QPointF(CARD_W / 2, 9))
        self.setRotation(tilt)
        self.setToolTip(
            f"{case.case_code} · {case.title} · trudność {case.difficulty}/5 · "
            'prawy przycisk myszy: kolejność warstw'
        )

    def boundingRect(self) -> QRectF:  # noqa: N802 - Qt override
        # Include the whole drop shadow, pin and hover transform. Qt uses this
        # rectangle to invalidate both the old and new painted areas on a move.
        return QRectF(-15, -17, CARD_W + 30, CARD_H + 34)

    def paint(
        self,
        painter: QPainter,
        option: QStyleOptionGraphicsItem,
        widget: QWidget | None = None,
    ) -> None:
        del option, widget
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        rect = QRectF(2, 7, CARD_W, CARD_H - 9)

        shadow = QPainterPath()
        shadow.addRoundedRect(rect.translated(3, 7), 4, 4)
        painter.fillPath(shadow, QColor(7, 5, 4, 130))

        # A folded file cover has a small tab and a real paper photograph under
        # a warm wash. Text remains sharp and uses the same ink colour as files.
        tab = QPainterPath()
        tab.addRoundedRect(QRectF(15, 3, 89, 22), 5, 5)
        painter.fillPath(tab, QColor("#bfb49d"))
        paper_path = QPainterPath()
        paper_path.addRoundedRect(rect, 4, 4)
        painter.save()
        painter.setClipPath(paper_path)
        painter.fillPath(paper_path, QColor("#d8cfbd"))
        painter.setOpacity(0.34)
        draw_cover(painter, "paper-texture.jpg", rect)
        painter.setOpacity(1.0)
        paper_light = QLinearGradient(rect.topLeft(), rect.bottomRight())
        paper_light.setColorAt(0, QColor(235, 225, 203, 46))
        paper_light.setColorAt(0.58, QColor(212, 201, 178, 28))
        paper_light.setColorAt(1, QColor(110, 90, 65, 38))
        painter.fillRect(rect, paper_light)
        painter.restore()
        painter.setPen(QPen(QColor("#9f947f"), 1))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(rect, 4, 4)

        # Metal pin: dark contact shadow, brass rim, red enamel and a point of light.
        pin = QPointF(CARD_W / 2, 9)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(11, 8, 7, 155))
        painter.drawEllipse(pin + QPointF(1.2, 2.6), 7.2, 7.2)
        pin_gradient = QRadialGradient(pin + QPointF(-2.1, -2.8), 8)
        pin_gradient.setColorAt(0, QColor("#e8c991"))
        pin_gradient.setColorAt(0.42, QColor("#ba9867"))
        pin_gradient.setColorAt(1, QColor("#594332"))
        painter.setPen(QPen(QColor("#4e3a2a"), 1))
        painter.setBrush(QBrush(pin_gradient))
        painter.drawEllipse(pin, 6.2, 6.2)
        painter.setPen(QPen(QColor("#6d2724"), 1))
        painter.setBrush(QColor("#9e3434"))
        painter.drawEllipse(pin, 3.8, 3.8)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(255, 226, 196, 185))
        painter.drawEllipse(pin + QPointF(-1.4, -1.7), 1.1, 1.1)

        painter.setPen(QColor("#6a6256"))
        painter.setFont(QFont("Courier Prime", 8, QFont.Weight.Bold))
        painter.drawText(
            QRectF(19, 29, 185, 18),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            f"AKTA  /  {self.case.case_code}",
        )
        painter.drawLine(QPointF(19, 49), QPointF(206, 49))

        status = {
            "active": "W TOKU",
            "solved": "ZAMKNIĘTA",
            "archived": "W ARCHIWUM",
            "available": "DO PODJĘCIA",
        }.get(self.case.status, self.case.status.upper())
        stamp = QColor("#963c35") if self.case.status == "active" else QColor("#756b5c")
        painter.save()
        painter.translate(267, 40)
        painter.rotate(-6)
        painter.setPen(QPen(QColor(stamp.red(), stamp.green(), stamp.blue(), 190), 1.1))
        painter.setFont(QFont("Courier Prime", 7, QFont.Weight.Bold))
        painter.drawRoundedRect(QRectF(-40, -8, 78, 17), 2, 2)
        painter.drawText(QRectF(-38, -7, 74, 15), Qt.AlignmentFlag.AlignCenter, status[:16])
        painter.restore()

        title_font = QFont("Special Elite", 15)
        painter.setPen(QColor("#26231f"))
        painter.setFont(title_font)
        title_rect = QRectF(19, 59, 187, 43)
        painter.save()
        painter.setClipRect(title_rect)
        painter.drawText(
            title_rect,
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop | Qt.TextFlag.TextWordWrap,
            self.case.title,
        )
        painter.restore()

        synopsis_font = QFont("DM Sans", 8)
        painter.setFont(synopsis_font)
        painter.setPen(QColor("#5e594f"))
        synopsis_rect = QRectF(19, 103, 188, 62)
        painter.save()
        painter.setClipRect(synopsis_rect)
        painter.drawText(
            synopsis_rect,
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop | Qt.TextFlag.TextWordWrap,
            self.case.synopsis,
        )
        painter.restore()

        photo_rect = QRectF(218, 60, 94, 108)
        painter.fillRect(photo_rect.adjusted(-2, -2, 2, 2), QColor("#91836d"))
        draw_cover(
            painter,
            "radio-studio.jpg",
            photo_rect,
            tint=QColor(31, 23, 20, 42),
            corner_radius=2,
        )
        painter.setPen(QPen(QColor(88, 72, 52, 150), 1))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRect(photo_rect)

        painter.setPen(QPen(QColor("#aa9f8b"), 1))
        painter.drawLine(QPointF(19, 176), QPointF(CARD_W - 17, 176))
        painter.setPen(QColor("#625a4d"))
        painter.setFont(QFont("Courier Prime", 8))
        painter.drawText(
            QRectF(19, 184, 175, 16),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            f"TRUDNOŚĆ   {self.case.difficulty}/5",
        )
        duration = f"{self.case.estimated_minutes} MIN" if self.case.estimated_minutes else "CZAS —"
        painter.drawText(
            QRectF(194, 184, 118, 16),
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
            duration,
        )
        painter.setPen(QColor("#8c3832"))
        painter.setFont(QFont("Courier Prime", 7, QFont.Weight.Bold))
        painter.drawText(
            QRectF(19, 203, CARD_W - 36, 15),
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
            "OTWÓRZ TECZKĘ  →",
        )

        if self.isSelected():
            painter.setPen(QPen(QColor("#c9aa76"), 1.6))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(rect.adjusted(-2, -2, 2, 2), 5, 5)

    def hoverEnterEvent(self, event) -> None:  # noqa: N802 - Qt override
        if not self._dragging:
            self.setZValue(self._layer + 10)
            self._animate_scale(1.018)
            self.setCursor(Qt.CursorShape.OpenHandCursor)
        super().hoverEnterEvent(event)

    def hoverLeaveEvent(self, event) -> None:  # noqa: N802 - Qt override
        if not self._dragging:
            self.setZValue(self._layer)
            self._animate_scale(1.0)
            self.setCursor(Qt.CursorShape.OpenHandCursor)
        super().hoverLeaveEvent(event)

    def _animate_scale(self, target: float) -> None:
        from PySide6.QtCore import QSettings

        self._scale_animation.stop()
        self._scale_animation.setDuration(
            0 if QSettings().value("accessibility/reduce-motion", False, type=bool) else 130
        )
        self._scale_animation.setStartValue(self.scale())
        self._scale_animation.setEndValue(target)
        self._scale_animation.start()

    def mousePressEvent(self, event) -> None:  # noqa: N802 - Qt override
        if event.button() == Qt.MouseButton.LeftButton:
            self._press_screen_pos = event.screenPos()
            self._dragging = True
            self._scale_animation.stop()
            self.setScale(1.0)
            top_layer = max(
                (
                    item._layer
                    for item in self.scene().items()
                    if isinstance(item, CaseBoardItem)
                ),
                default=self._layer,
            ) if self.scene() is not None else self._layer
            self.setZValue(top_layer + 20)
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
        super().mousePressEvent(event)
        event.accept()

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802 - Qt override
        super().mouseReleaseEvent(event)
        screen_pos = event.screenPos()
        is_click = (
            self._press_screen_pos is not None
            and (screen_pos - self._press_screen_pos).manhattanLength()
            < QApplication.startDragDistance()
        )
        self._press_screen_pos = None
        self._dragging = False
        self.setZValue(self._layer + 10)
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self.position_committed.emit(str(self.case.id), self.pos().x(), self.pos().y())
        if is_click:
            self.activated.emit(self.case.id)
        event.accept()

    def contextMenuEvent(self, event) -> None:  # noqa: N802 - Qt override
        menu = QMenu()
        front = menu.addAction("Przenieś na wierzch")
        back = menu.addAction("Przenieś na spód")
        chosen = menu.exec(event.screenPos())
        if chosen is None or self.scene() is None:
            event.accept()
            return
        visible_layers = [
            item._layer
            for item in self.scene().items()
            if isinstance(item, CaseBoardItem)
        ]
        if chosen == front:
            self._layer = max(visible_layers, default=0) + 1
        elif chosen == back:
            self._layer = min(visible_layers, default=0) - 1
        self.setZValue(self._layer)
        self.layer_committed.emit(str(self.case.id), self._layer)
        event.accept()

    def set_layer(self, layer: float) -> None:
        self._layer = float(layer)
        self.setZValue(self._layer)

    def itemChange(self, change, value):  # noqa: N802 - Qt override
        if change == QGraphicsItem.GraphicsItemChange.ItemPositionChange and self.scene() is not None:
            scene_rect = self.scene().sceneRect()
            point = value
            return QPointF(
                min(max(12.0, point.x()), max(12.0, scene_rect.width() - CARD_W - 10)),
                min(max(115.0, point.y()), max(115.0, scene_rect.height() - CARD_H - 10)),
            )
        return super().itemChange(change, value)


class CaseBoardView(QGraphicsView):
    case_opened = Signal(object)
    zoom_changed = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        self.board_scene = QGraphicsScene()
        super().__init__(self.board_scene, parent)
        self._items: list[CaseBoardItem] = []
        self._cork_surface_item = None
        self._saved_positions = self._read_positions()
        self._saved_layers = self._read_layers()
        self.setObjectName("caseBoard")
        self.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        self.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        self.setViewportUpdateMode(QGraphicsView.ViewportUpdateMode.MinimalViewportUpdate)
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
            raw = json.loads(settings.value("case-board/positions", "{}"))
        except (TypeError, ValueError):
            return {}
        if not isinstance(raw, dict):
            return {}
        valid: dict[str, list[float]] = {}
        for key, value in raw.items():
            if not isinstance(value, list) or len(value) != 2:
                continue
            try:
                x, y = float(value[0]), float(value[1])
            except (TypeError, ValueError):
                continue
            if math.isfinite(x) and math.isfinite(y) and 0 <= x <= 20_000 and 0 <= y <= 20_000:
                valid[str(key)] = [x, y]
        return valid

    def _save_position(self, case_id: str, x: float, y: float) -> None:
        from PySide6.QtCore import QSettings

        if not math.isfinite(x) or not math.isfinite(y):
            return
        self._saved_positions[case_id] = [round(x, 1), round(y, 1)]
        QSettings().setValue("case-board/positions", json.dumps(self._saved_positions))

    @staticmethod
    def _read_layers() -> dict[str, float]:
        from PySide6.QtCore import QSettings

        try:
            raw = json.loads(QSettings().value("case-board/layers", "{}"))
        except (TypeError, ValueError):
            return {}
        if not isinstance(raw, dict):
            return {}
        layers: dict[str, float] = {}
        for key, value in raw.items():
            try:
                layer = float(value)
            except (TypeError, ValueError):
                continue
            if math.isfinite(layer) and abs(layer) <= 10_000:
                layers[str(key)] = layer
        return layers

    def _save_layer(self, case_id: str, layer: float) -> None:
        from PySide6.QtCore import QSettings

        if not math.isfinite(layer):
            return
        self._saved_layers[case_id] = layer
        QSettings().setValue("case-board/layers", json.dumps(self._saved_layers))

    def populate(self, cases: list[CaseSummary]) -> None:
        from PySide6.QtCore import QSettings

        self.board_scene.clear()
        self._items.clear()
        groups: dict[int, list[CaseSummary]] = defaultdict(list)
        ordered_cases = sorted(cases, key=lambda item: (item.difficulty, item.case_code))
        order_by_id = {str(case.id): index for index, case in enumerate(ordered_cases)}
        for case in ordered_cases:
            groups[_lane_for(case.difficulty)].append(case)

        max_rows = max((len(items) for items in groups.values()), default=1)
        scene_height = max(690.0, 190.0 + max_rows * ROW_H, float(self.viewport().height()))
        self.board_scene.setSceneRect(QRectF(0, 0, SCENE_W, scene_height))
        self._cork_surface_item = add_corkboard_surface(self.board_scene, self.board_scene.sceneRect())
        self._paint_board(scene_height)

        added_default_position = False
        added_default_layer = False
        for lane_index, (title, subtitle) in enumerate(LANES):
            lane_x = lane_index * LANE_W
            lane_cases = groups[lane_index]
            self._paint_lane_header(lane_x, title, subtitle, len(lane_cases), lane_index)
            for row, case in enumerate(lane_cases):
                item = CaseBoardItem(case, self._tilt(case.id))
                self.board_scene.addItem(item)
                key = str(case.id)
                stored = self._saved_positions.get(key)
                default = [lane_x + 38 + (row % 2) * 16, 132 + row * ROW_H]
                position = stored if stored is not None else default
                x = min(max(12.0, float(position[0])), SCENE_W - CARD_W - 12)
                y = min(max(115.0, float(position[1])), scene_height - CARD_H - 12)
                if stored is None:
                    self._saved_positions[key] = [round(x, 1), round(y, 1)]
                    added_default_position = True
                item.setPos(x, y)
                layer = self._saved_layers.get(key, float(order_by_id[key]))
                if key not in self._saved_layers:
                    self._saved_layers[key] = layer
                    added_default_layer = True
                item.set_layer(layer)
                item.activated.connect(self.case_opened.emit)
                item.position_committed.connect(self._save_position)
                item.layer_committed.connect(self._save_layer)
                self._items.append(item)

        if added_default_position:
            QSettings().setValue("case-board/positions", json.dumps(self._saved_positions))
        if added_default_layer:
            QSettings().setValue("case-board/layers", json.dumps(self._saved_layers))

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt override
        super().resizeEvent(event)
        if self._cork_surface_item is None:
            return
        rect = self.board_scene.sceneRect()
        width = max(rect.width(), float(self.viewport().width()))
        height = max(rect.height(), float(self.viewport().height()))
        if width == rect.width() and height == rect.height():
            return
        rect.setWidth(width)
        rect.setHeight(height)
        self.board_scene.setSceneRect(rect)
        self.board_scene.removeItem(self._cork_surface_item)
        self._cork_surface_item = add_corkboard_surface(self.board_scene, rect)

    @staticmethod
    def _tilt(case_id: UUID) -> float:
        stable = sum(case_id.bytes)
        return ((stable % 7) - 3) * 0.34

    def _paint_board(self, height: float) -> None:
        # Brass lane rules and small fasteners are on the board itself, behind
        # the movable papers. There are no decorative strings pretending to be
        # evidence relationships.
        for lane in range(len(LANES)):
            x = lane * LANE_W
            self.board_scene.addLine(
                x + 13,
                103,
                x + LANE_W - 13,
                103,
                QPen(QColor(229, 201, 162, 105), 1),
            ).setZValue(-100)
            if lane:
                self.board_scene.addLine(
                    x,
                    22,
                    x,
                    height - 12,
                    QPen(QColor(16, 12, 9, 68), 1),
                ).setZValue(-100)
            for screw_x in (x + 20, x + LANE_W - 20):
                gradient = QRadialGradient(QPointF(screw_x, 91), 5)
                gradient.setColorAt(0, QColor("#d6bc92"))
                gradient.setColorAt(0.68, QColor("#887052"))
                gradient.setColorAt(1, QColor("#443321"))
                screw = self.board_scene.addEllipse(
                    screw_x - 3,
                    88,
                    6,
                    6,
                    QPen(QColor(25, 19, 14, 170), 0.8),
                    QBrush(gradient),
                )
                screw.setZValue(-90)

    def _paint_lane_header(self, x: float, title: str, subtitle: str, count: int, lane: int) -> None:
        number = self.board_scene.addText(f"0{lane + 1}", QFont("Special Elite", 13))
        number.setDefaultTextColor(QColor("#d1b68a"))
        number.setPos(x + 20, 20)
        heading = self.board_scene.addText(title, QFont("Courier Prime", 9, QFont.Weight.Bold))
        heading.setDefaultTextColor(QColor("#eee1ca"))
        heading.setPos(x + 59, 22)
        meta = self.board_scene.addText(subtitle, QFont("Courier Prime", 8))
        meta.setDefaultTextColor(QColor("#c0aa87"))
        meta.setPos(x + 59, 48)
        total = self.board_scene.addText(f"{count:02d} AKT", QFont("Courier Prime", 7, QFont.Weight.Bold))
        total.setDefaultTextColor(QColor("#d8c6a8"))
        total.setPos(x + LANE_W - 83, 48)

    def wheelEvent(self, event) -> None:  # noqa: N802 - Qt override
        steps = event.angleDelta().y() / 120
        factor = 1.12**steps
        current = self.transform().m11()
        target = min(1.65, max(0.45, current * factor))
        if not math.isclose(target, current):
            applied = target / current
            self.scale(applied, applied)
            self.zoom_changed.emit(f"{round(target * 100)}%")
        event.accept()

    def reset_zoom(self) -> None:
        self.resetTransform()
        self.zoom_changed.emit("100%")

    def set_reduced_motion(self, enabled: bool) -> None:
        duration = 0 if enabled else 130
        for item in self._items:
            item._scale_animation.setDuration(duration)
            if enabled:
                item.setScale(1.0)
