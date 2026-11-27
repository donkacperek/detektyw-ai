from collections.abc import Callable
import logging
from typing import Any

from PySide6.QtCore import QObject, QThread, Signal, Slot


logger = logging.getLogger("app.ui.worker")


class TaskThread(QThread):
    result = Signal(object)
    error = Signal(str)

    def __init__(self, function: Callable[[], Any], parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.function = function

    @Slot()
    def run(self) -> None:
        try:
            self.result.emit(self.function())
        except Exception as exc:
            safe_message = getattr(exc, "user_message", None)
            # Never log exception text: HTTP exceptions can include request data.
            logger.error("Background task failed; exception=%s", type(exc).__name__)
            self.error.emit(safe_message or type(exc).__name__)


class AsyncRunner(QObject):
    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._threads: set[TaskThread] = set()

    def submit(
        self,
        function: Callable[[], Any],
        on_result: Callable[[Any], None],
        on_error: Callable[[str], None],
    ) -> None:
        thread = TaskThread(function, self)
        thread.result.connect(on_result)
        thread.error.connect(on_error)
        thread.finished.connect(self._thread_finished)
        self._threads.add(thread)
        thread.start()

    @Slot()
    def _thread_finished(self) -> None:
        thread = self.sender()
        if isinstance(thread, TaskThread):
            self._threads.discard(thread)
            thread.deleteLater()

    def wait_for_done(self, timeout_ms: int = 3000) -> None:
        for thread in tuple(self._threads):
            if thread.isRunning():
                thread.wait(timeout_ms)
