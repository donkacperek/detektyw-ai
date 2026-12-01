import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app.platform.qt_runtime import prepare_qt_runtime

prepare_qt_runtime()

from PySide6.QtCore import QEventLoop, QTimer
from PySide6.QtWidgets import QApplication

from app.ai.settings import AIPreferences, get_ai_preferences
from app.services.interrogations.queries import InterrogationView
from app.ui.windows.main_window import MainWindow


def test_main_window_loads_and_reports_database_connection():
    application = QApplication.instance() or QApplication([])
    window = MainWindow()
    window.show()

    event_loop = QEventLoop()
    QTimer.singleShot(1600, event_loop.quit)
    event_loop.exec()

    assert window.windowTitle() == "AI DETEKTYW"
    assert window.pages.count() == 9
    assert window.database_status.text().endswith("Archiwum gotowe")
    assert window.case_library.result_label.text().startswith("Widoczne akta:")

    window.nav_cases.click()
    QTimer.singleShot(350, event_loop.quit)
    event_loop.exec()
    assert window.case_library.board._items
    case_id = window.case_library.board._items[0].case.id
    window.case_library.open_case.emit(case_id)
    QTimer.singleShot(350, event_loop.quit)
    event_loop.exec()
    assert window.pages.currentIndex() == 2
    assert window.case_detail.heading.text() == "Cisza przed północą"

    window.interrogation._show_interview(
        (
            InterrogationView(
                character_name="Anna Nowak",
                occupation="Konserwatorka",
                biography="Pracuje w muzeum.",
                kind="witness",
                gender="female",
                evidence=(),
                history=(),
                conversation_id=None,
                conversation_status=None,
                conversations=(),
                can_continue=False,
                can_start_new=True,
                conversation_state={
                    "trust": 0.5,
                    "stress": 0.2,
                    "cooperation": 0.5,
                    "frustration": 0.0,
                },
            ),
            AIPreferences(preferred_provider="openai", preferred_model="gpt-test"),
        )
    )
    assert not hasattr(window.interrogation, "external_consent")
    assert "Tryb online" in window.interrogation.privacy_notice.text()
    assert "do 12 ostatnich" in window.interrogation.privacy_notice.text()

    window.nav_ai.click()
    QTimer.singleShot(250, event_loop.quit)
    event_loop.exec()
    assert window.pages.currentIndex() == 3
    assert window.ai_settings.provider_combo.currentData() == get_ai_preferences().preferred_provider
    assert window.ai_settings.request_limit.value() == get_ai_preferences().max_requests_per_interrogation

    window._open_timeline(case_id)
    QTimer.singleShot(300, event_loop.quit)
    event_loop.exec()
    assert window.pages.currentIndex() == 7
    assert window.timeline.case_meta.text() == "Cisza przed północą"

    window._open_journal(case_id)
    QTimer.singleShot(300, event_loop.quit)
    event_loop.exec()
    assert window.pages.currentIndex() == 8
    assert window.journal.case_meta.text() == "Cisza przed północą"

    window.close()
    application.processEvents()
