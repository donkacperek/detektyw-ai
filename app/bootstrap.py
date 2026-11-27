import sys

from app.platform.qt_runtime import prepare_qt_runtime

prepare_qt_runtime()

from PySide6.QtWidgets import QApplication

from app.ui.styles.theme import load_dark_theme, register_app_fonts
from app.ui.windows.main_window import MainWindow


def create_application() -> QApplication:
    app = QApplication(sys.argv)
    app.setApplicationName("AI DETEKTYW")
    app.setOrganizationName("AI DETEKTYW")
    app.setStyle("Fusion")
    register_app_fonts()
    app.setStyleSheet(load_dark_theme())
    return app


def run() -> int:
    application = create_application()
    window = MainWindow()
    window.show()
    return application.exec()
