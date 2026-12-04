"""The final case report, typed on paper like the evidence sheets."""

from __future__ import annotations

from datetime import date
from uuid import UUID

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import (
    QAbstractButton,
    QButtonGroup,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from app.services.investigations.report import (
    FiledReport,
    ReportForm,
    get_report_form,
    submit_report,
)
from app.ui.components.notebook import MONTHS_GENITIVE, LinedPageEdit
from app.ui.components.paper_frame import PaperFrame
from app.ui.worker import AsyncRunner


INK = QColor("#2a2620")
FADED_INK = QColor("#a39886")
RED_INK = QColor("#9b2420")


class TypedChoice(QAbstractButton):
    """A typewritten form field: ``[X]`` for check boxes or ``(•)`` for one choice."""

    def __init__(self, text: str, detail: str = "", *, radio: bool = False, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setText(text)
        self.detail = detail
        self.radio = radio
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAccessibleName(f"{text}. {detail}" if detail else text)
        self.setMinimumHeight(30)

    def sizeHint(self) -> QSize:  # noqa: N802 - Qt override
        metrics = self.fontMetrics()
        return QSize(metrics.horizontalAdvance(self.text() + self.detail) + 80, 30)

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt override
        del event
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        ink = INK if self.isEnabled() else FADED_INK
        box = QRectF(2, (self.height() - 15) / 2, 15, 15)
        painter.setPen(QPen(ink, 1.4))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        if self.radio:
            painter.drawEllipse(box)
            if self.isChecked():
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(RED_INK)
                painter.drawEllipse(box.adjusted(3.5, 3.5, -3.5, -3.5))
        else:
            painter.drawRect(box)
            if self.isChecked():
                painter.setPen(QPen(RED_INK, 2.2))
                painter.drawLine(box.topLeft() + QPointF(2.5, 2.5), box.bottomRight() - QPointF(2.5, 2.5))
                painter.drawLine(QPointF(box.right() - 2.5, box.top() + 2.5), QPointF(box.left() + 2.5, box.bottom() - 2.5))
        if self.underMouse() and self.isEnabled():
            painter.setPen(QPen(QColor(155, 36, 32, 90), 1))
            painter.drawLine(QPointF(26, self.height() - 4), QPointF(self.width() - 4, self.height() - 4))
        if self.hasFocus():
            painter.setPen(QPen(RED_INK, 1, Qt.PenStyle.DotLine))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5))
        font = QFont("Courier Prime", 12)
        painter.setFont(font)
        painter.setPen(ink)
        text_rect = QRectF(28, 0, self.width() - 30, self.height())
        metrics = painter.fontMetrics()
        main = metrics.elidedText(self.text(), Qt.TextElideMode.ElideRight, int(text_rect.width()))
        painter.drawText(text_rect, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, main)
        if self.detail:
            used = metrics.horizontalAdvance(main) + 10
            painter.setFont(QFont("Courier Prime", 10))
            painter.setPen(FADED_INK if self.isEnabled() else QColor("#beb3a0"))
            painter.drawText(
                text_rect.adjusted(used, 0, 0, 0),
                Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                painter.fontMetrics().elidedText(self.detail, Qt.TextElideMode.ElideRight, int(max(0, text_rect.width() - used))),
            )


class CaseReportPage(QWidget):
    back_requested = Signal()
    report_filed = Signal()

    def __init__(self, async_runner: AsyncRunner, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.async_runner = async_runner
        self.case_id: UUID | None = None
        self._form: ReportForm | None = None
        self._busy = False
        self._generation = 0
        self._loaded_case: UUID | None = None

        root = QVBoxLayout(self)
        root.setContentsMargins(40, 20, 40, 18)
        root.setSpacing(12)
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

        scroll = QScrollArea()
        scroll.setObjectName("reportDesk")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        desk = QWidget()
        desk.setObjectName("reportDeskHost")
        desk_layout = QHBoxLayout(desk)
        desk_layout.setContentsMargins(0, 6, 0, 30)
        desk_layout.addStretch(1)
        self.sheet = PaperFrame(stamp_at_top=True)
        self.sheet.setObjectName("reportSheet")
        self.sheet.setMinimumWidth(720)
        self.sheet.setMaximumWidth(920)
        desk_layout.addWidget(self.sheet, 12)
        desk_layout.addStretch(1)
        scroll.setWidget(desk)
        root.addWidget(scroll, 1)

        self.paper = QVBoxLayout(self.sheet)
        self.paper.setContentsMargins(64, 46, 64, 44)
        self.paper.setSpacing(6)

        letterhead = QLabel("BIURO ŚLEDCZE  ·  ARCHIWUM SPRAW KRYMINALNYCH")
        letterhead.setObjectName("reportLetterhead")
        self.paper.addWidget(letterhead)
        title_row = QHBoxLayout()
        title = QLabel("Protokół zamknięcia sprawy")
        title.setObjectName("reportTitle")
        title_row.addWidget(title)
        title_row.addStretch(1)
        self.signature_code = QLabel("")
        self.signature_code.setObjectName("reportMeta")
        title_row.addWidget(self.signature_code, 0, Qt.AlignmentFlag.AlignBottom)
        self.paper.addLayout(title_row)
        self.meta = QLabel("")
        self.meta.setObjectName("reportMeta")
        self.meta.setWordWrap(True)
        self.paper.addWidget(self.meta)
        self.paper.addWidget(self._rule(double=True))
        self.intro = QLabel(
            "Na podstawie zebranego materiału dowodowego i przeprowadzonych przesłuchań "
            "prowadzący śledztwo ustala, co następuje:"
        )
        self.intro.setObjectName("reportText")
        self.intro.setWordWrap(True)
        self.paper.addWidget(self.intro)

        self.people_host, self.people_grid = self._section("I.", "Osoby przesłuchane w sprawie")
        self.people_note = self._note("Zaznacz osoby, których zeznania zostały wykorzystane. "
                                      "Wpisać można tylko osoby faktycznie przesłuchane.")
        self.paper.addWidget(self.people_note)
        self.people_group = QButtonGroup(self)
        self.people_group.setExclusive(False)

        self.evidence_host, self.evidence_grid = self._section("II.", "Dowody powołane w sprawie")
        self.evidence_note = self._note("Wskaż dowody, na których opiera się oskarżenie. Gwiazdką (*) "
                                        "oznaczono dowody, które przeanalizowałeś. Dowody bez związku "
                                        "ze sprawą obniżają ocenę raportu.")
        self.paper.addWidget(self.evidence_note)
        self.evidence_group = QButtonGroup(self)
        self.evidence_group.setExclusive(False)

        self.culprit_host, self.culprit_grid = self._section("III.", "Wskazany sprawca")
        self.culprit_group = QButtonGroup(self)
        self.culprit_group.setExclusive(True)

        self._heading("IV.", "Motyw")
        self.motive_input = LinedPageEdit()
        self.motive_input.setObjectName("reportField")
        self.motive_input.setPlaceholderText("Dlaczego sprawca to zrobił? (nieobowiązkowe)")
        self.motive_input.setFixedHeight(96)
        self.paper.addWidget(self.motive_input)

        self._heading("V.", "Przebieg zdarzeń")
        self.story_input = LinedPageEdit()
        self.story_input.setObjectName("reportField")
        self.story_input.setPlaceholderText("Jak przebiegło zdarzenie, krok po kroku? (nieobowiązkowe)")
        self.story_input.setFixedHeight(140)
        self.paper.addWidget(self.story_input)

        self.verdict_box = QFrame()
        self.verdict_box.setObjectName("reportVerdict")
        self.verdict_layout = QVBoxLayout(self.verdict_box)
        self.verdict_layout.setContentsMargins(0, 8, 0, 0)
        self.verdict_layout.setSpacing(6)
        self.paper.addWidget(self.verdict_box)
        self.verdict_box.setVisible(False)

        self.paper.addSpacing(18)
        sign_row = QHBoxLayout()
        sign_row.addStretch(1)
        sign_block = QVBoxLayout()
        sign_block.setSpacing(0)
        self.signature = QLabel("")
        self.signature.setObjectName("reportSignature")
        self.signature.setAlignment(Qt.AlignmentFlag.AlignCenter)
        sign_block.addWidget(self.signature)
        sign_line = QLabel("." * 42)
        sign_line.setObjectName("reportMeta")
        sign_line.setAlignment(Qt.AlignmentFlag.AlignCenter)
        sign_block.addWidget(sign_line)
        sign_caption = QLabel("podpis prowadzącego śledztwo")
        sign_caption.setObjectName("reportNote")
        sign_caption.setAlignment(Qt.AlignmentFlag.AlignCenter)
        sign_block.addWidget(sign_caption)
        sign_row.addLayout(sign_block)
        self.paper.addLayout(sign_row)

        self.paper.addSpacing(16)
        actions = QHBoxLayout()
        self.status = QLabel("")
        self.status.setObjectName("reportNote")
        self.status.setWordWrap(True)
        actions.addWidget(self.status, 1)
        self.submit_button = QPushButton("Złóż raport i zamknij sprawę")
        self.submit_button.setObjectName("reportSubmit")
        self.submit_button.setMinimumHeight(42)
        self.submit_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.submit_button.clicked.connect(self._submit)
        actions.addWidget(self.submit_button)
        self.paper.addLayout(actions)

    # ----- building blocks ----------------------------------------------
    def _rule(self, *, double: bool = False) -> QFrame:
        rule = QFrame()
        rule.setObjectName("reportRuleDouble" if double else "reportRule")
        rule.setFixedHeight(3 if double else 1)
        return rule

    def _heading(self, number: str, text: str) -> None:
        self.paper.addSpacing(16)
        label = QLabel(f"{number}  {text.upper()}")
        label.setObjectName("reportSection")
        self.paper.addWidget(label)
        self.paper.addWidget(self._rule())

    def _note(self, text: str) -> QLabel:
        label = QLabel(text)
        label.setObjectName("reportNote")
        label.setWordWrap(True)
        return label

    def _section(self, number: str, text: str) -> tuple[QWidget, QGridLayout]:
        self._heading(number, text)
        host = QWidget()
        grid = QGridLayout(host)
        grid.setContentsMargins(0, 4, 0, 0)
        grid.setHorizontalSpacing(18)
        grid.setVerticalSpacing(0)
        self.paper.addWidget(host)
        return host, grid

    @staticmethod
    def _lock(choice: TypedChoice, locked: bool) -> None:
        # A filed report stays fully legible; it just no longer reacts to clicks.
        choice.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, locked)
        choice.setFocusPolicy(Qt.FocusPolicy.NoFocus if locked else Qt.FocusPolicy.StrongFocus)
        choice.setCursor(Qt.CursorShape.ArrowCursor if locked else Qt.CursorShape.PointingHandCursor)

    @staticmethod
    def _clear(grid: QGridLayout, group: QButtonGroup) -> None:
        for button in list(group.buttons()):
            group.removeButton(button)
        while grid.count():
            widget = grid.takeAt(0).widget()
            if widget is not None:
                widget.deleteLater()

    # ----- loading -------------------------------------------------------
    def open_case(self, case_id: UUID) -> None:
        self.case_id = case_id
        self._generation += 1
        generation = self._generation
        self._busy = False
        self.status.setText("Wczytuję akta do raportu…")
        self.submit_button.setEnabled(False)
        self.async_runner.submit(
            lambda: get_report_form(case_id),
            lambda form: self._show(form) if generation == self._generation else None,
            lambda error: self._failed(error) if generation == self._generation else None,
        )

    def _show(self, form: ReportForm) -> None:
        self._form = form
        self.case_meta.setText(form.case_title)
        self.signature_code.setText(f"Sygn. akt: {form.case_code}")
        today = date.today()
        filed_on = form.filed.filed_at.astimezone().date() if form.filed else today
        self.meta.setText(
            f"Sprawa: {form.case_title}\n"
            f"Prowadzący: det. {form.detective or '—'}\n"
            f"Data sporządzenia: {filed_on.day} {MONTHS_GENITIVE[filed_on.month - 1]} {filed_on.year} r."
        )
        self.signature.setText(form.detective)
        filed = form.filed

        self._clear(self.people_grid, self.people_group)
        for index, person in enumerate(form.people):
            role = "podejrzany" if person.kind == "suspect" else "świadek"
            detail = f"{role}, {person.occupation.lower()}"
            if not person.questioned:
                detail += "  (nie przesłuchano)"
            choice = TypedChoice(person.name, detail)
            choice.setProperty("person_id", str(person.id))
            choice.setEnabled(person.questioned)
            self._lock(choice, filed is not None or not form.can_file)
            choice.setChecked(
                person.id in filed.questioned_ids if filed else person.questioned
            )
            self.people_group.addButton(choice)
            self.people_grid.addWidget(choice, index, 0)

        self._clear(self.evidence_grid, self.evidence_group)
        rows = (len(form.evidence) + 1) // 2
        for index, item in enumerate(form.evidence):
            mark = "*" if item.analyzed else " "
            choice = TypedChoice(f"{item.code}{mark} {item.name}")
            choice.setProperty("code", item.code)
            self._lock(choice, filed is not None or not form.can_file)
            choice.setChecked(bool(filed and item.code in filed.evidence_codes))
            self.evidence_group.addButton(choice)
            self.evidence_grid.addWidget(choice, index % rows if rows else 0, index // rows if rows else 0)

        self._clear(self.culprit_grid, self.culprit_group)
        suspects = [person for person in form.people if person.kind == "suspect"]
        for index, person in enumerate(suspects):
            choice = TypedChoice(person.name, person.occupation.lower(), radio=True)
            choice.setProperty("person_id", str(person.id))
            self._lock(choice, filed is not None or not form.can_file)
            choice.setChecked(bool(filed and filed.culprit_id == person.id))
            self.culprit_group.addButton(choice)
            self.culprit_grid.addWidget(choice, index // 2, index % 2)

        editable = filed is None and form.can_file
        new_case = self._loaded_case != form.case_id
        self._loaded_case = form.case_id
        for field, value in (
            (self.motive_input, filed.motive if filed else ""),
            (self.story_input, filed.reconstruction if filed else ""),
        ):
            # Keep a draft the player is still writing; replace it only on another case.
            if filed is not None or new_case:
                field.setPlainText(value)
            field.setReadOnly(not editable)
        if filed:
            self.motive_input.setPlaceholderText("—")
            self.story_input.setPlaceholderText("—")

        self._show_verdict(filed)
        self.sheet.stamp = "SPRAWA ZAMKNIĘTA" if filed else None
        self.sheet.update()
        self.submit_button.setVisible(filed is None)
        self.submit_button.setEnabled(editable)
        if filed:
            self.status.setText("Raport został złożony. Sprawa jest zamknięta, a wynik trafił do rankingu.")
        elif not form.started:
            self.status.setText("Najpierw rozpocznij śledztwo w aktach sprawy.")
        elif not form.can_file:
            self.status.setText("Śledztwo nie jest aktywne, więc raportu nie można złożyć.")
        else:
            self.status.setText("Złożenie raportu zamyka sprawę. Potem nie da się już przesłuchiwać ani zmienić wskazań.")

    def _show_verdict(self, filed: FiledReport | None) -> None:
        while self.verdict_layout.count():
            item = self.verdict_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        self.verdict_box.setVisible(filed is not None)
        if filed is None:
            return
        heading = QLabel("VI.  ROZSTRZYGNIĘCIE")
        heading.setObjectName("reportSection")
        self.verdict_layout.addSpacing(10)
        self.verdict_layout.addWidget(heading)
        self.verdict_layout.addWidget(self._rule())
        score = QLabel(f"Ocena raportu: {filed.score} / 100 pkt")
        score.setObjectName("reportScore")
        self.verdict_layout.addWidget(score)
        verdict = QLabel(
            f"Sprawca wskazany prawidłowo: {filed.true_culprit_name}."
            if filed.culprit_correct
            else f"Wskazano niewłaściwą osobę ({filed.culprit_name}). "
            f"Faktycznym sprawcą był(a) {filed.true_culprit_name}."
        )
        verdict.setObjectName("reportVerdictGood" if filed.culprit_correct else "reportVerdictBad")
        verdict.setWordWrap(True)
        self.verdict_layout.addWidget(verdict)
        for part in filed.parts:
            line = QLabel(f"{part.label:.<44} {part.points:>3} / {part.max_points}   ({part.detail})")
            line.setObjectName("reportLedger")
            self.verdict_layout.addWidget(line)
        truth_title = QLabel("Ustalenia końcowe")
        truth_title.setObjectName("reportSubheading")
        self.verdict_layout.addSpacing(8)
        self.verdict_layout.addWidget(truth_title)
        motive = QLabel(filed.truth_motive)
        motive.setObjectName("reportText")
        motive.setWordWrap(True)
        self.verdict_layout.addWidget(motive)
        steps = QLabel("\n".join(f"{index}. {step}" for index, step in enumerate(filed.truth_method, start=1)))
        steps.setObjectName("reportText")
        steps.setWordWrap(True)
        self.verdict_layout.addWidget(steps)

    # ----- filing --------------------------------------------------------
    def _checked(self, group: QButtonGroup, prop: str) -> list[str]:
        return [str(button.property(prop)) for button in group.buttons() if button.isChecked()]

    def _submit(self) -> None:
        if self.case_id is None or self._form is None or self._busy:
            return
        culprit = self._checked(self.culprit_group, "person_id")
        evidence = self._checked(self.evidence_group, "code")
        people = self._checked(self.people_group, "person_id")
        if not culprit:
            self.status.setText("Wskaż sprawcę w punkcie III.")
            return
        if not evidence:
            self.status.setText("Wskaż przynajmniej jeden dowód w punkcie II.")
            return
        name = next(
            (button.text() for button in self.culprit_group.buttons() if button.isChecked()), ""
        )
        answer = QMessageBox.question(
            self,
            "Złożyć raport?",
            f"Oskarżasz: {name}.\nDowody: {len(evidence)}, przesłuchane osoby: {len(people)}.\n\n"
            "Po złożeniu raportu sprawa zostanie zamknięta i nie da się już nic zmienić. Kontynuować?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        self._busy = True
        self.submit_button.setEnabled(False)
        self.status.setText("Składam raport…")
        case_id = self.case_id
        motive, story = self.motive_input.toPlainText(), self.story_input.toPlainText()
        self.async_runner.submit(
            lambda: submit_report(
                case_id,
                culprit_id=UUID(culprit[0]),
                evidence_codes=evidence,
                questioned_ids=[UUID(value) for value in people],
                motive=motive,
                reconstruction=story,
            ),
            lambda _filed: self._filed(case_id),
            self._submit_failed,
        )

    def _filed(self, case_id: UUID) -> None:
        self._busy = False
        self.report_filed.emit()
        if self.case_id == case_id:
            self.open_case(case_id)

    def _submit_failed(self, error: str) -> None:
        self._busy = False
        self.submit_button.setEnabled(True)
        self.status.setText(f"Nie udało się złożyć raportu: {error}")

    def _failed(self, error: str) -> None:
        self.status.setText(f"Nie udało się wczytać akt: {error}")
        self.submit_button.setEnabled(False)
