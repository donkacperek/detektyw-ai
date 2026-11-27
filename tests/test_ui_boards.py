import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from uuid import UUID

from app.platform.qt_runtime import prepare_qt_runtime

prepare_qt_runtime()

from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from app.services.cases.queries import CaseSummary
from app.services.investigations.board import BoardEvidence
from app.ui.components.case_board import CARD_H, CARD_W, CaseBoardItem, CaseBoardView
from app.ui.pages.deduction_board import DeductionBoardPage, DeductionEvidenceItem, EvidenceConnectionItem


def _application() -> QApplication:
    return QApplication.instance() or QApplication([])


def test_case_card_drag_commits_position_and_invalidates_its_shadow_area():
    app = _application()
    view = CaseBoardView()
    view.resize(680, 500)
    view.board_scene.setSceneRect(0, 0, 900, 700)
    item = CaseBoardItem(
        CaseSummary(
            id=UUID(int=1),
            case_code="TEST-01",
            title="Testowa sprawa",
            synopsis="Krótki opis sprawy.",
            difficulty=2,
            status="available",
            estimated_minutes=30,
        )
    )
    view.board_scene.addItem(item)
    item.setPos(100, 120)
    committed: list[tuple[float, float]] = []
    item.position_committed.connect(lambda _key, x, y: committed.append((x, y)))
    view.show()
    QTest.qWait(40)

    start = view.mapFromScene(item.mapToScene(QPointF(CARD_W / 2, CARD_H / 2)))
    finish = start + QPoint(92, 54)
    QTest.mousePress(view.viewport(), Qt.MouseButton.LeftButton, pos=start)
    QTest.mouseMove(view.viewport(), finish, delay=45)
    QTest.mouseRelease(view.viewport(), Qt.MouseButton.LeftButton, pos=finish)
    app.processEvents()

    assert item.pos().x() > 150
    assert item.pos().y() > 150
    assert committed and committed[-1] == (item.pos().x(), item.pos().y())
    assert item.boundingRect().contains(QPointF(-13, -15))
    assert view.viewportUpdateMode() == view.ViewportUpdateMode.MinimalViewportUpdate
    view.close()


def test_deduction_threads_follow_moved_evidence_and_can_be_removed():
    app = _application()
    page = DeductionBoardPage(async_runner=None)
    first = BoardEvidence(
        id=UUID(int=11), code="E01", name="Karta inwentarzowa", description="Waga o 21:02.",
        category="document", location_name="Archiwum", importance=5,
    )
    second = BoardEvidence(
        id=UUID(int=12), code="E02", name="Płyta w szafce", description="Pozostawiono ją w archiwum.",
        category="object", location_name="Archiwum", importance=4,
    )
    page._render_board((first, second))
    page._link_mode = True
    page._link_first = str(first.id)
    page._evidence_clicked(second.id)
    page._save_timer.stop()

    lines = [item for item in page.canvas.board_scene.items() if isinstance(item, EvidenceConnectionItem)]
    assert len(lines) == 1
    initial_start = lines[0].path().pointAtPercent(0)
    moved_item = page._items[str(first.id)]
    moved_item.setPos(moved_item.pos() + QPointF(70, 40))
    QTest.qWait(30)
    app.processEvents()

    lines = [item for item in page.canvas.board_scene.items() if isinstance(item, EvidenceConnectionItem)]
    assert len(lines) == 1
    expected_start = page._edge_anchor(moved_item, page._items[str(second.id)].mapToScene(QPointF(130, 92)))
    assert lines[0].path().pointAtPercent(0) == expected_start
    assert lines[0].path().pointAtPercent(0) != initial_start

    lines[0].setSelected(True)
    page._remove_selected_connection()
    page._save_timer.stop()
    assert page._connections == []
    assert not [item for item in page.canvas.board_scene.items() if isinstance(item, EvidenceConnectionItem)]
    page.close()
