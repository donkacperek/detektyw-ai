from __future__ import annotations

from datetime import date
from uuid import UUID

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QButtonGroup,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from app.services.cases.journal import (
    DEFAULT_NOTEBOOK_TITLE,
    NOTEBOOK_COLORS,
    CaseJournal,
    JournalPage as NotebookPageData,
    NotebookSummary,
    create_notebook,
    delete_notebook,
    list_notebooks,
    list_pages,
    rename_notebook,
    save_page,
)
from app.ui.components.notebook import (
    COVER_COLORS,
    MONTHS_GENITIVE,
    CalendarGrid,
    ColorSwatch,
    LinedPageEdit,
    NotebookCover,
    NotebookSpread,
    long_date,
    page_count_label,
)
from app.ui.worker import AsyncRunner


class NotebookDialog(QDialog):
    """Name a new notebook and pick its cover, or rename an existing one."""

    def __init__(
        self,
        parent: QWidget | None = None,
        *,
        title: str = "",
        color: str = "black",
        rename: bool = False,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Zmień nazwę notesu" if rename else "Nowy notes")
        self.setObjectName("notebookDialog")
        self.setMinimumWidth(420)
        root = QVBoxLayout(self)
        root.setContentsMargins(26, 22, 26, 20)
        root.setSpacing(12)
        heading = QLabel("Zmień nazwę notesu" if rename else "Załóż nowy notes")
        heading.setObjectName("panelTitle")
        root.addWidget(heading)
        hint = QLabel(
            "Na przykład „Notes służbowy”, „Obserwacje — studio” albo „Kalendarz grudzień”."
        )
        hint.setObjectName("muted")
        hint.setWordWrap(True)
        root.addWidget(hint)
        self.name_input = QLineEdit(title)
        self.name_input.setMaxLength(60)
        self.name_input.setPlaceholderText("Nazwa notesu")
        root.addWidget(self.name_input)
        self.color = color
        self.swatches = QButtonGroup(self)
        if not rename:
            label = QLabel("Okładka")
            label.setObjectName("sectionLabel")
            root.addWidget(label)
            row = QHBoxLayout()
            row.setSpacing(6)
            for key in NOTEBOOK_COLORS:
                swatch = ColorSwatch(key)
                swatch.setChecked(key == color)
                swatch.clicked.connect(lambda _checked=False, value=key: self._pick(value))
                self.swatches.addButton(swatch)
                row.addWidget(swatch)
            row.addStretch(1)
            root.addLayout(row)
        self.error = QLabel("")
        self.error.setObjectName("statusBad")
        root.addWidget(self.error)
        actions = QHBoxLayout()
        actions.addStretch(1)
        cancel = QPushButton("Anuluj")
        cancel.setObjectName("quietButton")
        cancel.clicked.connect(self.reject)
        actions.addWidget(cancel)
        self.accept_button = QPushButton("Zapisz nazwę" if rename else "Załóż notes")
        self.accept_button.setObjectName("primaryButton")
        self.accept_button.clicked.connect(self._accept)
        actions.addWidget(self.accept_button)
        root.addLayout(actions)
        self.name_input.returnPressed.connect(self._accept)
        self.name_input.selectAll()

    def _pick(self, color: str) -> None:
        self.color = color

    def _accept(self) -> None:
        if not self.name_input.text().strip():
            self.error.setText("Podaj nazwę notesu.")
            return
        self.accept()

    @property
    def title(self) -> str:
        return self.name_input.text().strip()


class JournalPage(QWidget):
    back_requested = Signal()

    def __init__(self, async_runner: AsyncRunner, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.async_runner = async_runner
        self.case_id: UUID | None = None
        self._journal: CaseJournal | None = None
        self._notebook: NotebookSummary | None = None
        self._pages: dict[date, str] = {}
        self._day = date.today()
        self._dirty = False
        self._loading_text = False
        self._saving = False
        self._pending_save: tuple[UUID, UUID, date, str] | None = None
        self._focus_notebook: UUID | None = None
        self._generation = 0

        self._autosave = QTimer(self)
        self._autosave.setSingleShot(True)
        self._autosave.setInterval(900)
        self._autosave.timeout.connect(self._flush)

        root = QVBoxLayout(self)
        root.setContentsMargins(40, 20, 40, 24)
        root.setSpacing(14)
        header = QHBoxLayout()
        back = QPushButton("←  Akta sprawy")
        back.setObjectName("quietButton")
        back.clicked.connect(self._back)
        header.addWidget(back)
        header.addStretch(1)
        self.case_meta = QLabel("")
        self.case_meta.setObjectName("monoMeta")
        header.addWidget(self.case_meta)
        root.addLayout(header)

        titles = QVBoxLayout()
        titles.setSpacing(4)
        title = QLabel("Dziennik detektywa")
        title.setObjectName("pageTitle")
        titles.addWidget(title)
        self.status = QLabel("Twoje notesy służbowe. Każdy dzień to osobna strona.")
        self.status.setObjectName("muted")
        titles.addWidget(self.status)
        root.addLayout(titles)

        body = QHBoxLayout()
        body.setSpacing(22)

        shelf = QFrame()
        shelf.setObjectName("plainSection")
        shelf.setFixedWidth(236)
        shelf_layout = QVBoxLayout(shelf)
        shelf_layout.setContentsMargins(0, 0, 0, 0)
        shelf_layout.setSpacing(8)
        shelf_title = QLabel("Twoje notesy")
        shelf_title.setObjectName("sectionLabel")
        shelf_layout.addWidget(shelf_title)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.shelf_host = QWidget()
        self.shelf_layout = QVBoxLayout(self.shelf_host)
        self.shelf_layout.setContentsMargins(0, 0, 6, 0)
        self.shelf_layout.setSpacing(4)
        self.shelf_layout.addStretch(1)
        scroll.setWidget(self.shelf_host)
        shelf_layout.addWidget(scroll, 1)
        self.cover_group = QButtonGroup(self)
        self.cover_group.setExclusive(True)
        self.new_button = QPushButton("+  Nowy notes")
        self.new_button.setObjectName("secondaryButton")
        self.new_button.clicked.connect(self._new_notebook)
        shelf_layout.addWidget(self.new_button)
        manage = QHBoxLayout()
        manage.setSpacing(6)
        self.rename_button = QPushButton("Zmień nazwę")
        self.rename_button.setObjectName("quietButton")
        self.rename_button.clicked.connect(self._rename_notebook)
        manage.addWidget(self.rename_button)
        self.delete_button = QPushButton("Usuń notes")
        self.delete_button.setObjectName("dangerQuietButton")
        self.delete_button.clicked.connect(self._delete_notebook)
        manage.addWidget(self.delete_button)
        shelf_layout.addLayout(manage)
        body.addWidget(shelf)

        self.stack = QStackedWidget()
        empty = QFrame()
        empty.setObjectName("notebookEmpty")
        empty_layout = QVBoxLayout(empty)
        empty_layout.addStretch(1)
        empty_title = QLabel("Nie masz jeszcze notesu")
        empty_title.setObjectName("panelTitle")
        empty_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        empty_layout.addWidget(empty_title)
        empty_hint = QLabel(
            "Załóż notes służbowy i zapisuj w nim przebieg śledztwa dzień po dniu.\n"
            "Notesów może być kilka, np. osobny na obserwacje i osobny na przesłuchania."
        )
        empty_hint.setObjectName("muted")
        empty_hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        empty_hint.setWordWrap(True)
        empty_layout.addWidget(empty_hint)
        self.empty_create = QPushButton("Załóż pierwszy notes")
        self.empty_create.setObjectName("primaryButton")
        self.empty_create.clicked.connect(self._new_notebook)
        empty_layout.addWidget(self.empty_create, 0, Qt.AlignmentFlag.AlignCenter)
        empty_layout.addStretch(2)
        self.stack.addWidget(empty)

        self.spread = NotebookSpread()
        spread_layout = QHBoxLayout(self.spread)
        spread_layout.setContentsMargins(46, 40, 46, 42)
        spread_layout.setSpacing(64)

        left_page = QVBoxLayout()
        left_page.setSpacing(10)
        self.notebook_title = QLabel("")
        self.notebook_title.setObjectName("notebookTitle")
        self.notebook_title.setWordWrap(True)
        left_page.addWidget(self.notebook_title)
        self.notebook_meta = QLabel("")
        self.notebook_meta.setObjectName("notebookMeta")
        left_page.addWidget(self.notebook_meta)
        rule = QFrame()
        rule.setObjectName("notebookRule")
        rule.setFixedHeight(1)
        left_page.addWidget(rule)
        self.calendar = CalendarGrid()
        self.calendar.setObjectName("notebookCalendar")
        self.calendar.day_selected.connect(self._pick_day)
        left_page.addWidget(self.calendar)
        month_title = QLabel("Zapiski w tym notesie")
        month_title.setObjectName("notebookSection")
        left_page.addWidget(month_title)
        self.index_host = QWidget()
        self.index_layout = QVBoxLayout(self.index_host)
        self.index_layout.setContentsMargins(0, 0, 0, 0)
        self.index_layout.setSpacing(0)
        index_scroll = QScrollArea()
        index_scroll.setObjectName("notebookIndex")
        index_scroll.setWidgetResizable(True)
        index_scroll.setFrameShape(QFrame.Shape.NoFrame)
        index_scroll.setWidget(self.index_host)
        left_page.addWidget(index_scroll, 1)
        spread_layout.addLayout(left_page, 1)

        right_page = QVBoxLayout()
        right_page.setSpacing(6)
        self.day_label = QLabel("")
        self.day_label.setObjectName("notebookDate")
        right_page.addWidget(self.day_label)
        self.day_hint = QLabel("")
        self.day_hint.setObjectName("notebookMeta")
        right_page.addWidget(self.day_hint)
        self.text = LinedPageEdit()
        self.text.setPlaceholderText(
            "Zapisz, co ustaliłeś tego dnia. Godzinę dopisz sam, jeśli jest ważna…"
        )
        self.text.textChanged.connect(self._text_changed)
        right_page.addWidget(self.text, 1)
        footer = QHBoxLayout()
        self.save_state = QLabel("")
        self.save_state.setObjectName("notebookMeta")
        footer.addWidget(self.save_state, 1)
        self.clear_button = QPushButton("Wyrwij kartkę")
        self.clear_button.setObjectName("notebookAction")
        self.clear_button.setToolTip("Usuwa zapis z tego dnia")
        self.clear_button.clicked.connect(self._clear_page)
        footer.addWidget(self.clear_button)
        right_page.addLayout(footer)
        spread_layout.addLayout(right_page, 1)
        self.stack.addWidget(self.spread)
        body.addWidget(self.stack, 1)
        root.addLayout(body, 1)
        self._set_enabled(False)

    # ----- loading -------------------------------------------------------
    def open_case(self, case_id: UUID) -> None:
        self._flush()
        self.case_id = case_id
        self._generation += 1
        self._notebook = None
        self._pages = {}
        self._set_enabled(False)
        self.status.setText("Otwieram twoje notesy…")
        self._reload_notebooks()

    def _reload_notebooks(self) -> None:
        case_id, generation = self.case_id, self._generation
        if case_id is None:
            return
        self.async_runner.submit(
            lambda: list_notebooks(case_id),
            lambda journal: self._notebooks_loaded(journal) if generation == self._generation else None,
            lambda error: self._failed(error) if generation == self._generation else None,
        )

    def _notebooks_loaded(self, journal: CaseJournal) -> None:
        self._journal = journal
        self.case_meta.setText(journal.case_title)
        count = len(journal.notebooks)
        self.status.setText(
            "Twoje notesy służbowe. Każdy dzień to osobna strona."
            if count
            else "Załóż notes, aby zacząć prowadzić dziennik."
        )
        for button in list(self.cover_group.buttons()):
            self.cover_group.removeButton(button)
        while self.shelf_layout.count() > 1:
            widget = self.shelf_layout.takeAt(0).widget()
            if widget is not None:
                widget.deleteLater()
        wanted = self._focus_notebook or (self._notebook.id if self._notebook else None)
        self._focus_notebook = None
        selected = next((item for item in journal.notebooks if item.id == wanted), None)
        if selected is None and journal.notebooks:
            selected = journal.notebooks[0]
        for notebook in journal.notebooks:
            cover = NotebookCover(notebook.title, notebook.color, page_count_label(notebook.page_count))
            cover.setChecked(selected is not None and notebook.id == selected.id)
            cover.clicked.connect(lambda _checked=False, value=notebook: self._open_notebook(value))
            self.cover_group.addButton(cover)
            self.shelf_layout.insertWidget(self.shelf_layout.count() - 1, cover)
        self.new_button.setEnabled(True)
        self.empty_create.setEnabled(True)
        if selected is None:
            self._notebook = None
            self.stack.setCurrentIndex(0)
            self._set_enabled(False)
            return
        if self._notebook is None or self._notebook.id != selected.id:
            self._open_notebook(selected)
        else:
            self._notebook = selected
            self._show_notebook_meta()

    def _open_notebook(self, notebook: NotebookSummary) -> None:
        self._flush()
        self._notebook = notebook
        self._pages = {}
        self.stack.setCurrentIndex(1)
        self.spread.set_cover(notebook.color)
        self._show_notebook_meta()
        self._set_enabled(False)
        self.save_state.setText("Otwieram notes…")
        case_id, notebook_id, generation = self.case_id, notebook.id, self._generation
        if case_id is None:
            return
        self.async_runner.submit(
            lambda: list_pages(case_id, notebook_id),
            lambda pages: self._pages_loaded(notebook_id, pages) if generation == self._generation else None,
            lambda error: self._failed(error) if generation == self._generation else None,
        )

    def _pages_loaded(self, notebook_id: UUID, pages: tuple[NotebookPageData, ...]) -> None:
        if self._notebook is None or self._notebook.id != notebook_id:
            return
        self._pages = {page.entry_date: page.content for page in pages}
        self._set_enabled(True)
        self._refresh_marks()
        self._show_day(self._day)

    # ----- rendering -----------------------------------------------------
    def _show_notebook_meta(self) -> None:
        if self._notebook is None:
            return
        self.notebook_title.setText(self._notebook.title)
        created = self._notebook.created_at.astimezone().date()
        self.notebook_meta.setText(
            f"Założony {created.day} {MONTHS_GENITIVE[created.month - 1]} {created.year}"
            f"  ·  okładka: {COVER_COLORS.get(self._notebook.color, ('', '—'))[1].lower()}"
        )

    def _refresh_marks(self) -> None:
        self.calendar.set_marked(set(self._pages))
        while self.index_layout.count():
            widget = self.index_layout.takeAt(0).widget()
            if widget is not None:
                widget.deleteLater()
        if not self._pages:
            empty = QLabel("Ten notes jest jeszcze pusty.")
            empty.setObjectName("notebookIndexEmpty")
            self.index_layout.addWidget(empty)
        for day in sorted(self._pages, reverse=True):
            first_line = next((line.strip() for line in self._pages[day].splitlines() if line.strip()), "")
            button = QPushButton(f"{day.strftime('%d.%m.%Y')}   {first_line[:38]}")
            button.setObjectName("notebookIndexRow")
            button.setProperty("selected", day == self._day)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(lambda _checked=False, value=day: self._pick_day(value))
            self.index_layout.addWidget(button)
        self.index_layout.addStretch(1)

    def _show_day(self, day: date) -> None:
        self._day = day
        self.calendar.select(day)
        self.day_label.setText(long_date(day))
        today = date.today()
        delta = (day - today).days
        self.day_hint.setText(
            "Dzisiejsza strona" if delta == 0
            else "Wczoraj" if delta == -1
            else "Jutro" if delta == 1
            else f"{abs(delta)} dni temu" if delta < 0
            else f"Za {delta} dni"
        )
        self._loading_text = True
        self.text.setPlainText(self._pages.get(day, ""))
        self._loading_text = False
        self._dirty = False
        self.save_state.setText("Strona zapisana" if day in self._pages else "Pusta strona")
        self.clear_button.setEnabled(day in self._pages)
        for index in range(self.index_layout.count()):
            widget = self.index_layout.itemAt(index).widget()
            if isinstance(widget, QPushButton):
                widget.setProperty("selected", widget.text().startswith(day.strftime("%d.%m.%Y")))
                widget.style().unpolish(widget)
                widget.style().polish(widget)

    # ----- editing -------------------------------------------------------
    def _pick_day(self, day: date) -> None:
        if day == self._day and self._notebook is not None:
            self.calendar.select(day)
            return
        self._flush()
        self._show_day(day)

    def _text_changed(self) -> None:
        if self._loading_text or self._notebook is None:
            return
        self._dirty = True
        self.save_state.setText("Piszę…")
        self._autosave.start()

    def _flush(self) -> None:
        """Save the open page now if it has unsaved changes."""
        self._autosave.stop()
        if not self._dirty or self._notebook is None or self.case_id is None:
            return
        self._dirty = False
        content = self.text.toPlainText()
        day = self._day
        if content.strip():
            self._pages[day] = content.rstrip()
        else:
            self._pages.pop(day, None)
        self._queue_save((self.case_id, self._notebook.id, day, content))
        self._refresh_marks()
        self.clear_button.setEnabled(day in self._pages)

    def _queue_save(self, job: tuple[UUID, UUID, date, str]) -> None:
        # Saves run one at a time so two quick edits never race for the same page.
        if self._saving:
            self._pending_save = job
            return
        self._saving = True
        self.save_state.setText("Zapisuję…")
        case_id, notebook_id, day, content = job
        self.async_runner.submit(
            lambda: save_page(case_id, notebook_id, day, content),
            lambda _result: self._saved(notebook_id),
            self._save_failed,
        )

    def _saved(self, notebook_id: UUID) -> None:
        self._saving = False
        if self._pending_save is not None:
            job, self._pending_save = self._pending_save, None
            self._queue_save(job)
            return
        if not self._dirty:
            self.save_state.setText("Zapisano w notesie")
        if self._notebook is not None and self._notebook.id == notebook_id:
            self._update_cover_count()

    def _update_cover_count(self) -> None:
        if self._notebook is None:
            return
        for button in self.cover_group.buttons():
            if isinstance(button, NotebookCover) and button.isChecked():
                button.detail = page_count_label(len(self._pages))
                button.update()

    def _save_failed(self, error: str) -> None:
        self._saving = False
        self._pending_save = None
        self.save_state.setText(f"Nie udało się zapisać: {error}")

    def _clear_page(self) -> None:
        if self._notebook is None or self._day not in self._pages:
            return
        answer = QMessageBox.question(
            self,
            "Wyrwij kartkę",
            f"Usunąć zapis z dnia {self._day.strftime('%d.%m.%Y')}? Tej zmiany nie można cofnąć.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        self._loading_text = True
        self.text.clear()
        self._loading_text = False
        self._dirty = True
        self._flush()
        self.save_state.setText("Kartka usunięta")

    # ----- notebooks -----------------------------------------------------
    def _new_notebook(self) -> None:
        if self.case_id is None:
            return
        count = len(self._journal.notebooks) if self._journal else 0
        dialog = NotebookDialog(
            self, title=DEFAULT_NOTEBOOK_TITLE if count == 0 else f"Notes nr {count + 1}"
        )
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        self._flush()
        case_id, title, color = self.case_id, dialog.title, dialog.color
        self.new_button.setEnabled(False)
        self.async_runner.submit(
            lambda: create_notebook(case_id, title, color),
            self._created,
            self._failed,
        )

    def _created(self, notebook_id: UUID) -> None:
        self._focus_notebook = notebook_id
        self._notebook = None
        self._day = date.today()
        self._reload_notebooks()

    def _rename_notebook(self) -> None:
        if self.case_id is None or self._notebook is None:
            return
        dialog = NotebookDialog(self, title=self._notebook.title, rename=True)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        case_id, notebook_id, title = self.case_id, self._notebook.id, dialog.title
        self.async_runner.submit(
            lambda: rename_notebook(case_id, notebook_id, title),
            lambda _result: self._reload_notebooks(),
            self._failed,
        )

    def _delete_notebook(self) -> None:
        if self.case_id is None or self._notebook is None:
            return
        pages = len(self._pages)
        answer = QMessageBox.question(
            self,
            "Usuń notes",
            f"Usunąć notes „{self._notebook.title}” razem ze wszystkimi stronami ({pages})? "
            "Tej zmiany nie można cofnąć.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        self._autosave.stop()
        self._dirty = False
        case_id, notebook_id = self.case_id, self._notebook.id
        self._notebook = None
        self._set_enabled(False)
        self.async_runner.submit(
            lambda: delete_notebook(case_id, notebook_id),
            lambda _result: self._reload_notebooks(),
            self._failed,
        )

    # ----- misc ----------------------------------------------------------
    def _set_enabled(self, enabled: bool) -> None:
        for widget in (self.text, self.calendar, self.rename_button, self.delete_button):
            widget.setEnabled(enabled)
        self.clear_button.setEnabled(enabled and self._day in self._pages)
        self.new_button.setEnabled(self.case_id is not None)

    def _back(self) -> None:
        self._flush()
        self.back_requested.emit()

    def hideEvent(self, event) -> None:  # noqa: N802 - Qt override
        self._flush()
        super().hideEvent(event)

    def _failed(self, error: str) -> None:
        self.new_button.setEnabled(self.case_id is not None)
        self.status.setText(f"Nie udało się wykonać operacji na dzienniku: {error}")
        self.status.setObjectName("statusBad")
        self.status.style().unpolish(self.status)
        self.status.style().polish(self.status)
