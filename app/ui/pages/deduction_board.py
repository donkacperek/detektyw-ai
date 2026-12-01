from __future__ import annotations

import math
from copy import deepcopy
from uuid import UUID

from PySide6.QtCore import QPointF, QRectF, QTimer, Qt, Signal
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPainterPathStroker, QPen
from PySide6.QtWidgets import (
    QFrame,
    QGraphicsObject,
    QGraphicsPathItem,
    QGraphicsItem,
    QGraphicsScene,
    QGraphicsView,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QMenu,
    QPushButton,
    QStyleOptionGraphicsItem,
    QVBoxLayout,
    QWidget,
)

from app.services.investigations.board import BoardEvidence, DeductionBoard, open_deduction_board, save_deduction_layout
from app.ui.components.cork_frame import CorkFrame
from app.ui.images import add_corkboard_surface
from app.ui.worker import AsyncRunner


CATEGORY_MARKS = {"document": "DOC", "object": "OBJ", "recording": "REC", "testimony": "TXT", "digital_trace": "DIG", "photo": "IMG", "analysis": "LAB", "other": "ARC"}


class EvidenceConnectionItem(QGraphicsPathItem):
    """A selectable, curved thread drawn behind the evidence cards."""

    def __init__(self, source: str, target: str, path: QPainterPath) -> None:
        super().__init__(path)
        self.source, self.target = source, target
        self.setData(0, source)
        self.setData(1, target)
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsSelectable, True)
        self.setAcceptHoverEvents(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip("Połączenie dowodów · kliknij, aby zaznaczyć")

    def shape(self) -> QPainterPath:
        stroker = QPainterPathStroker()
        stroker.setWidth(12)
        return stroker.createStroke(self.path())

    def paint(self, painter: QPainter, option, widget=None) -> None:
        del option, widget
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(20, 10, 8, 145), 5.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.drawPath(self.path())
        color = QColor("#d5b276") if self.isSelected() else QColor("#a6423b")
        painter.setPen(QPen(color, 2.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.drawPath(self.path())
        for point in (self.path().pointAtPercent(0), self.path().pointAtPercent(1)):
            painter.setPen(QPen(QColor("#3c2a1e"), 1))
            painter.setBrush(QColor("#b7925e"))
            painter.drawEllipse(point, 3.1, 3.1)


class DeductionEvidenceItem(QGraphicsObject):
    clicked = Signal(object)
    moved = Signal(str, float, float)
    position_preview = Signal()
    layer_changed = Signal(str, float)
    W, H = 260.0, 184.0

    def __init__(self, item: BoardEvidence) -> None:
        super().__init__()
        self.evidence = item
        self._press: QPointF | None = None
        self.setFlags(
            QGraphicsObject.GraphicsItemFlag.ItemIsMovable
            | QGraphicsObject.GraphicsItemFlag.ItemIsSelectable
            | QGraphicsObject.GraphicsItemFlag.ItemSendsGeometryChanges
        )
        self.setAcceptHoverEvents(True)
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self.setToolTip(f"{item.code} · {item.name} · prawy przycisk myszy: kolejność warstw")

    def boundingRect(self):  # noqa: N802 - Qt override
        return QRectF(0, 0, self.W + 8, self.H + 8)

    def paint(self, painter: QPainter, option: QStyleOptionGraphicsItem, widget: QWidget | None = None) -> None:
        del option, widget
        rect = QRectF(2, 3, self.W, self.H)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.fillRect(rect.translated(3, 5), QColor(0, 0, 0, 95))
        paper = QLinearGradient(rect.topLeft(), rect.bottomRight())
        paper.setColorAt(0, QColor("#e0d7c6"))
        paper.setColorAt(1, QColor("#cbc1af"))
        painter.setPen(QPen(QColor("#a99f8e"), 1))
        painter.setBrush(paper)
        painter.drawRect(rect)
        painter.setPen(QColor("#8f3531"))
        painter.setFont(QFont("Courier Prime", 10, QFont.Weight.Bold))
        painter.drawText(QRectF(17, 12, 38, 31), Qt.AlignmentFlag.AlignLeft, CATEGORY_MARKS.get(self.evidence.category, "ARC"))
        painter.setPen(QColor("#716a5e"))
        painter.setFont(QFont("Consolas", 8, QFont.Weight.Bold))
        painter.drawText(QRectF(57, 14, 185, 20), Qt.AlignmentFlag.AlignLeft, f"{self.evidence.code}    waga {self.evidence.importance}/5")
        painter.setPen(QColor("#2a2825"))
        painter.setFont(QFont("DM Serif Display", 13))
        # Two lines of title fit between the header and the description; never overlap it.
        title_rect = QRectF(17, 38, self.W - 34, 48)
        painter.save()
        painter.setClipRect(title_rect)
        painter.drawText(title_rect, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignBottom | Qt.TextFlag.TextWordWrap, self.evidence.name)
        painter.restore()
        painter.setPen(QColor("#5e594f"))
        painter.setFont(QFont("DM Sans", 8))
        painter.drawText(QRectF(17, 89, self.W - 34, 48), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop | Qt.TextFlag.TextWordWrap, self.evidence.description[:125])
        painter.setPen(QPen(QColor("#a59a87"), 1))
        painter.drawLine(QPointF(17, 146), QPointF(self.W - 12, 146))
        painter.setPen(QColor("#625a4d"))
        painter.setFont(QFont("Consolas", 7))
        painter.drawText(QRectF(17, 151, self.W - 34, 16), Qt.AlignmentFlag.AlignLeft, self.evidence.location_name)
        if self.isSelected():
            painter.setPen(QPen(QColor("#9e3434"), 2))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRect(rect.adjusted(-2, -2, 2, 2))

    def mousePressEvent(self, event) -> None:  # noqa: N802 - Qt override
        self._press = event.scenePos()
        self.setCursor(Qt.CursorShape.ClosedHandCursor)
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802 - Qt override
        super().mouseReleaseEvent(event)
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        if self._press is not None and (event.scenePos() - self._press).manhattanLength() < 8:
            self.clicked.emit(self.evidence.id)
        self._press = None
        self.moved.emit(str(self.evidence.id), self.pos().x(), self.pos().y())

    def itemChange(self, change, value):  # noqa: N802 - Qt override
        if change == QGraphicsItem.GraphicsItemChange.ItemPositionHasChanged:
            self.position_preview.emit()
        return super().itemChange(change, value)

    def contextMenuEvent(self, event) -> None:  # noqa: N802 - Qt override
        self._show_layer_menu(event, str(self.evidence.id))

    def _show_layer_menu(self, event, key: str) -> None:
        if self.scene() is None:
            event.accept()
            return
        self.setSelected(True)
        menu = QMenu()
        front = menu.addAction("Przenieś na wierzch")
        back = menu.addAction("Przenieś na spód")
        chosen = menu.exec(event.screenPos())
        candidates = [
            item
            for item in self.scene().items()
            if isinstance(item, (DeductionEvidenceItem, DeductionNoteItem))
        ]
        if chosen == front:
            layer = max((item.zValue() for item in candidates), default=0) + 1
        elif chosen == back:
            layer = max(-4, min((item.zValue() for item in candidates), default=0) - 1)
        else:
            event.accept()
            return
        self.setZValue(layer)
        self.layer_changed.emit(key, layer)
        event.accept()


class DeductionNoteItem(QGraphicsObject):
    moved = Signal(int, float, float)
    layer_changed = Signal(str, float)
    W, H = 220.0, 152.0

    def __init__(self, index: int, title: str, body: str) -> None:
        super().__init__()
        self.index, self.title, self.body = index, title, body
        self._press: QPointF | None = None
        self.setFlags(
            QGraphicsObject.GraphicsItemFlag.ItemIsMovable
            | QGraphicsObject.GraphicsItemFlag.ItemIsSelectable
            | QGraphicsObject.GraphicsItemFlag.ItemSendsGeometryChanges
        )
        self.setCursor(Qt.CursorShape.OpenHandCursor)

    def boundingRect(self):  # noqa: N802 - Qt override
        return QRectF(-2, -1, self.W + 8, self.H + 11)

    def paint(self, painter: QPainter, option: QStyleOptionGraphicsItem, widget: QWidget | None = None) -> None:
        del option, widget
        rect = QRectF(1, 3, self.W, self.H)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.fillRect(rect.translated(2, 4), QColor(0, 0, 0, 90))
        painter.fillRect(rect, QColor("#e5d6a9"))
        painter.setPen(QPen(QColor("#c4b58d"), 1))
        painter.drawRect(rect)
        painter.setPen(QPen(QColor("#9e3434"), 1))
        painter.setBrush(QColor("#9e3434"))
        painter.drawEllipse(QPointF(self.W / 2, 6), 4, 4)
        painter.setPen(QColor("#635842"))
        painter.setFont(QFont("Consolas", 8, QFont.Weight.Bold))
        painter.drawText(QRectF(14, 15, self.W - 28, 18), Qt.AlignmentFlag.AlignLeft, self.title.upper()[:32])
        painter.setPen(QColor("#393329"))
        painter.setFont(QFont("DM Sans", 9))
        painter.drawText(QRectF(14, 41, self.W - 28, self.H - 52), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop | Qt.TextFlag.TextWordWrap, self.body[:300])

    def mousePressEvent(self, event) -> None:  # noqa: N802 - Qt override
        self._press = event.scenePos()
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802 - Qt override
        super().mouseReleaseEvent(event)
        self.moved.emit(self.index, self.pos().x(), self.pos().y())
        self._press = None

    def contextMenuEvent(self, event) -> None:  # noqa: N802 - Qt override
        DeductionEvidenceItem._show_layer_menu(self, event, f"note:{self.index}")


class DeductionCanvas(QGraphicsView):
    zoom_changed = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        self.board_scene = QGraphicsScene()
        super().__init__(self.board_scene, parent)
        self.setObjectName("deductionCanvas")
        self.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setViewportUpdateMode(QGraphicsView.ViewportUpdateMode.MinimalViewportUpdate)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._cork_surface_item = None

    def set_board_rect(self, rect: QRectF) -> None:
        self.board_scene.setSceneRect(rect)
        if self._cork_surface_item is not None:
            self.board_scene.removeItem(self._cork_surface_item)
        self._cork_surface_item = add_corkboard_surface(self.board_scene, rect)

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt override
        super().resizeEvent(event)
        if self._cork_surface_item is None:
            return
        rect = self.board_scene.sceneRect()
        width = max(rect.width(), float(self.viewport().width()))
        height = max(rect.height(), float(self.viewport().height()))
        if width != rect.width() or height != rect.height():
            rect.setWidth(width)
            rect.setHeight(height)
            self.set_board_rect(rect)

    def drawBackground(self, painter: QPainter, rect: QRectF) -> None:  # noqa: N802 - Qt override
        painter.fillRect(rect, QColor("#38291f"))

    def wheelEvent(self, event) -> None:  # noqa: N802 - Qt override
        factor = 1.12 if event.angleDelta().y() > 0 else 1 / 1.12
        current = self.transform().m11()
        if 0.45 <= current * factor <= 1.65:
            self.scale(factor, factor)
            self.zoom_changed.emit(f"{round(current * factor * 100)}%")
        event.accept()


class DeductionBoardPage(QWidget):
    back_requested = Signal()
    evidence_requested = Signal(object)

    def __init__(self, async_runner: AsyncRunner, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.async_runner = async_runner
        self.case_id: UUID | None = None
        self.session_id: UUID | None = None
        self._data: DeductionBoard | None = None
        self._positions: dict[str, list[float]] = {}
        self._layers: dict[str, float] = {}
        self._connections: list[dict[str, str]] = []
        self._notes: list[dict[str, object]] = []
        self._items: dict[str, DeductionEvidenceItem] = {}
        self._note_items: list[DeductionNoteItem] = []
        self._link_first: str | None = None
        self._link_mode = False
        self._save_busy = False
        self._dirty = False
        self._revision = 0
        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.setInterval(650)
        self._save_timer.timeout.connect(self._persist)
        self._connection_redraw_timer = QTimer(self)
        self._connection_redraw_timer.setSingleShot(True)
        self._connection_redraw_timer.setInterval(16)
        self._connection_redraw_timer.timeout.connect(self._redraw_connections)

        root = QVBoxLayout(self)
        root.setContentsMargins(40, 20, 40, 22)
        root.setSpacing(14)
        header = QHBoxLayout()
        back = QPushButton("←  Akta sprawy")
        back.setObjectName("quietButton")
        back.clicked.connect(self.back_requested.emit)
        header.addWidget(back)
        header.addStretch(1)
        self.case_meta = QLabel("")
        self.case_meta.setObjectName("monoMeta")
        header.addWidget(self.case_meta)
        root.addLayout(header)

        title_row = QHBoxLayout()
        title_column = QVBoxLayout()
        title_column.setSpacing(4)
        self.title = QLabel("Tablica dedukcji")
        self.title.setObjectName("pageTitle")
        title_column.addWidget(self.title)
        self.save_label = QLabel("Układ i notatki zapisują się automatycznie.")
        self.save_label.setObjectName("muted")
        title_column.addWidget(self.save_label)
        title_row.addLayout(title_column, 1)
        evidence_button = QPushButton("Archiwum dowodów")
        evidence_button.setObjectName("secondaryButton")
        evidence_button.clicked.connect(self._open_evidence)
        title_row.addWidget(evidence_button, 0, Qt.AlignmentFlag.AlignBottom)
        root.addLayout(title_row)

        toolbar = QHBoxLayout()
        toolbar.setSpacing(8)
        self.link_button = QPushButton("Połącz dowody")
        self.link_button.setObjectName("secondaryButton")
        self.link_button.setCheckable(True)
        self.link_button.toggled.connect(self._set_link_mode)
        toolbar.addWidget(self.link_button)
        self.remove_link_button = QPushButton("Usuń połączenie")
        self.remove_link_button.setObjectName("quietButton")
        self.remove_link_button.clicked.connect(self._remove_selected_connection)
        toolbar.addWidget(self.remove_link_button)
        note_button = QPushButton("Dodaj notatkę")
        note_button.setObjectName("secondaryButton")
        note_button.clicked.connect(self._add_note)
        toolbar.addWidget(note_button)
        toolbar.addStretch(1)
        self.help_label = QLabel("Przeciągnij dowody, by je ułożyć. Kółko myszy przybliża, prawy przycisk zmienia warstwę.")
        self.help_label.setObjectName("boardHint")
        toolbar.addWidget(self.help_label)
        self.zoom_label = QLabel("100%")
        self.zoom_label.setObjectName("monoMeta")
        toolbar.addWidget(self.zoom_label)
        reset = QPushButton("Dopasuj widok")
        reset.setObjectName("secondaryButton")
        reset.clicked.connect(self._reset_zoom)
        toolbar.addWidget(reset)
        root.addLayout(toolbar)

        self.canvas = DeductionCanvas()
        self.canvas.zoom_changed.connect(self.zoom_label.setText)
        self.canvas_frame = CorkFrame(self.canvas)
        root.addWidget(self.canvas_frame, 1)

    def open_case(self, case_id: UUID) -> None:
        self.case_id = case_id
        self._data = None
        self.session_id = None
        self.title.setText("Otwieram tablicę…")
        self.async_runner.submit(lambda: open_deduction_board(case_id), self._loaded, self._failed)

    def _loaded(self, data: DeductionBoard) -> None:
        self._data = data
        self.session_id = data.session_id
        self.case_id = data.case_id
        self.case_meta.setText(f"{data.case_code}  /  {data.case_title}")
        self.title.setText("Tablica dedukcji")
        self._positions = {str(key): list(value) for key, value in (data.layout.get("positions", {}) or {}).items()}
        self._layers = {
            str(key): float(value)
            for key, value in (data.layout.get("layers", {}) or {}).items()
            if isinstance(value, (int, float)) and math.isfinite(float(value))
        }
        self._connections = [dict(item) for item in data.layout.get("connections", []) or []]
        self._notes = [dict(item) for item in data.layout.get("notes", []) or []]
        self._render_board(data.evidence)

    def _render_board(self, evidence: tuple[BoardEvidence, ...]) -> None:
        self.canvas.board_scene.clear()
        self.canvas._cork_surface_item = None
        self._items.clear()
        self._note_items.clear()
        self._link_first = None
        self._link_mode = False
        self.link_button.setChecked(False)
        columns = 4
        rows = max(2, math.ceil((len(evidence) + len(self._notes)) / columns))
        self.canvas.set_board_rect(QRectF(0, 0, 390 * columns, 210 + rows * 290))
        for index, item in enumerate(evidence):
            graphics_item = DeductionEvidenceItem(item)
            self.canvas.board_scene.addItem(graphics_item)
            key = str(item.id)
            default = [55 + (index % columns) * 380, 138 + (index // columns) * 282]
            position = self._positions.get(key, default)
            graphics_item.setZValue(self._layers.get(key, float(index)))
            graphics_item.setPos(float(position[0]), float(position[1]))
            graphics_item.clicked.connect(self._evidence_clicked)
            graphics_item.moved.connect(self._position_changed)
            graphics_item.position_preview.connect(self._schedule_connection_redraw)
            graphics_item.layer_changed.connect(self._layer_changed)
            self._items[key] = graphics_item
        for index, data in enumerate(self._notes):
            note = DeductionNoteItem(index, str(data.get("title", "Notatka")), str(data.get("body", "")))
            self.canvas.board_scene.addItem(note)
            note.setPos(float(data.get("x", 55 + index * 240)), float(data.get("y", 180)))
            note.setZValue(self._layers.get(f"note:{index}", float(len(evidence) + index)))
            note.moved.connect(self._note_moved)
            note.layer_changed.connect(self._layer_changed)
            self._note_items.append(note)
        self._redraw_connections()

    def _evidence_clicked(self, evidence_id: UUID) -> None:
        key = str(evidence_id)
        if self._link_mode:
            if self._link_first is None:
                self._link_first = key
                self._items[key].setSelected(True)
                self.help_label.setText("Wybierz drugi dowód, który chcesz połączyć.")
                return
            first = self._link_first
            if first != key:
                pair = {"source": first, "target": key}
                reverse = {"source": key, "target": first}
                if pair not in self._connections and reverse not in self._connections:
                    self._connections.append(pair)
                    self._redraw_connections()
                    self._mark_dirty()
            self._items[first].setSelected(False)
            self._link_first = None
            self.help_label.setText("Wybierz pierwszy dowód do połączenia.")
            return
        self.evidence_requested.emit(self.case_id)

    def _set_link_mode(self, enabled: bool) -> None:
        self._link_mode = enabled
        self._link_first = None
        self.help_label.setText(
            "Wybierz pierwszy dowód do połączenia."
            if enabled
            else "Przeciągnij dowody, by je ułożyć. Kółko myszy przybliża, prawy przycisk zmienia warstwę."
        )

    def _redraw_connections(self) -> None:
        for item in self.canvas.board_scene.items():
            if isinstance(item, EvidenceConnectionItem):
                self.canvas.board_scene.removeItem(item)
        for connection in self._connections:
            source = self._items.get(connection.get("source", ""))
            target = self._items.get(connection.get("target", ""))
            if source is None or target is None:
                continue
            source_center = source.mapToScene(QPointF(source.W / 2, source.H / 2))
            target_center = target.mapToScene(QPointF(target.W / 2, target.H / 2))
            start = self._edge_anchor(source, target_center)
            end = self._edge_anchor(target, source_center)
            delta = end - start
            length = math.hypot(delta.x(), delta.y())
            if length < 1:
                continue
            normal = QPointF(-delta.y() / length, delta.x() / length)
            side = 1 if connection.get("source", "") < connection.get("target", "") else -1
            bend = min(88.0, max(26.0, length * 0.12)) * side
            control_one = start + delta * 0.32 + normal * bend
            control_two = end - delta * 0.32 + normal * bend
            path = QPainterPath(start)
            path.cubicTo(control_one, control_two, end)
            line = EvidenceConnectionItem(
                connection.get("source", ""), connection.get("target", ""), path
            )
            line.setZValue(-5)
            self.canvas.board_scene.addItem(line)

    @staticmethod
    def _edge_anchor(item: DeductionEvidenceItem, toward: QPointF) -> QPointF:
        center = item.mapToScene(QPointF(item.W / 2, item.H / 2))
        dx, dy = toward.x() - center.x(), toward.y() - center.y()
        scale_x = (item.W / 2 - 4) / abs(dx) if abs(dx) > 0.001 else float("inf")
        scale_y = (item.H / 2 - 4) / abs(dy) if abs(dy) > 0.001 else float("inf")
        scale = min(scale_x, scale_y)
        return center + QPointF(dx * scale, dy * scale)

    def _schedule_connection_redraw(self) -> None:
        if not self._connection_redraw_timer.isActive():
            self._connection_redraw_timer.start()

    def _remove_selected_connection(self) -> None:
        selected = next(
            (
                item
                for item in self.canvas.board_scene.selectedItems()
                if isinstance(item, EvidenceConnectionItem)
            ),
            None,
        )
        if selected is None:
            self.help_label.setText("Zaznacz czerwony sznurek, który chcesz usunąć.")
            return
        source, target = selected.source, selected.target
        self._connections = [
            pair
            for pair in self._connections
            if not (pair.get("source") == source and pair.get("target") == target)
        ]
        self._redraw_connections()
        self._mark_dirty()
        self.help_label.setText("Połączenie usunięte. Zmiana zapisze się automatycznie.")

    def _position_changed(self, key: str, x: float, y: float) -> None:
        self._positions[key] = [round(x, 1), round(y, 1)]
        self._redraw_connections()
        self._mark_dirty()

    def _note_moved(self, index: int, x: float, y: float) -> None:
        if 0 <= index < len(self._notes):
            self._notes[index]["x"] = round(x, 1)
            self._notes[index]["y"] = round(y, 1)
            self._mark_dirty()

    def _layer_changed(self, key: str, layer: float) -> None:
        self._layers[key] = layer
        self._mark_dirty()

    def _add_note(self) -> None:
        body, accepted = QInputDialog.getMultiLineText(self, "Notatka detektywa", "Własna obserwacja")
        body = body.strip()
        if not accepted or not body:
            return
        index = len(self._notes)
        title = "Własna obserwacja"
        center = self.canvas.mapToScene(self.canvas.viewport().rect().center())
        note_x = center.x() - DeductionNoteItem.W / 2
        note_y = center.y() - DeductionNoteItem.H / 2
        note_data: dict[str, object] = {"title": title, "body": body[:3000], "x": note_x, "y": note_y}
        self._notes.append(note_data)
        note = DeductionNoteItem(index, title, body[:3000])
        self.canvas.board_scene.addItem(note)
        note.setPos(note_x, note_y)
        note.moved.connect(self._note_moved)
        self._note_items.append(note)
        self._mark_dirty()

    def _mark_dirty(self) -> None:
        self._revision += 1
        self._dirty = True
        self.save_label.setText("Zapisuję zmiany…")
        self._save_timer.start()

    def _persist(self) -> None:
        if not self._dirty or self.session_id is None or self._save_busy:
            return
        self._save_busy = True
        session_id = self.session_id
        revision = self._revision
        layout = deepcopy({"positions": self._positions, "layers": self._layers, "connections": self._connections, "notes": self._notes})
        self.async_runner.submit(
            lambda: save_deduction_layout(session_id, layout),
            lambda _result: self._saved(revision),
            self._failed,
        )

    def _saved(self, revision: int) -> None:
        self._save_busy = False
        self._dirty = self._revision != revision
        if self._dirty:
            self.save_label.setText("Zapisuję zmiany…")
            self._save_timer.start()
        else:
            self.save_label.setText("Układ, połączenia i notatki zapisane.")

    def _failed(self, error: str) -> None:
        self._save_busy = False
        self.save_label.setText(f"Nie udało się zapisać tablicy: {error}")
        self.save_label.setObjectName("statusBad")
        self.save_label.style().unpolish(self.save_label)
        self.save_label.style().polish(self.save_label)
        if self._data is None:
            self.title.setText("Tablica jest niedostępna")
            self.help_label.setText(
                f"{error}. Sprawdź połączenie z lokalnym PostgreSQL."
            )

    def _reset_zoom(self) -> None:
        self.canvas.resetTransform()
        self.canvas.zoom_changed.emit("100%")
        if self._data is not None:
            self.canvas.centerOn(self.canvas.board_scene.sceneRect().center())

    def _open_evidence(self) -> None:
        if self.case_id is not None:
            self.evidence_requested.emit(self.case_id)
