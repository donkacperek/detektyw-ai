import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app.platform.qt_runtime import prepare_qt_runtime

prepare_qt_runtime()

from PySide6.QtCore import QEventLoop, QTimer
from PySide6.QtWidgets import QApplication, QPushButton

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
    assert window.pages.count() == 5
    assert window.database_status.text().startswith("PostgreSQL: połączony")
    assert window.case_library.result_label.text().startswith("Znaleziono spraw: ")
    assert int(window.case_library.result_label.text().rsplit(" ", 1)[-1]) >= 1

    window.nav_cases.click()
    QTimer.singleShot(350, event_loop.quit)
    event_loop.exec()
    open_button = next(
        button
        for button in window.case_library.findChildren(QPushButton)
        if button.text() == "OTWÓRZ AKTA  →"
    )
    open_button.click()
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
                evidence=(),
                history=(),
            ),
            AIPreferences(preferred_provider="openai", preferred_model="gpt-test"),
        )
    )
    assert not hasattr(window.interrogation, "external_consent")
    assert "TRYB ONLINE" in window.interrogation.privacy_notice.text()
    assert "do 10 ostatnich" in window.interrogation.privacy_notice.text()

    window.nav_ai.click()
    QTimer.singleShot(250, event_loop.quit)
    event_loop.exec()
    assert window.pages.currentIndex() == 3
    assert window.ai_settings.provider_combo.currentData() == get_ai_preferences().preferred_provider

    window.close()
    application.processEvents()
