from __future__ import annotations

import asyncio
from uuid import UUID

from PySide6.QtCore import QSignalBlocker, Qt, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from app.ai.settings import AIPreferences, build_ai_orchestrator, get_ai_preferences
from app.services.interrogations.interview import InterrogationTurn, ask_character
from app.services.interrogations.conversations import (
    resume_interrogation,
    start_new_interrogation,
)
from app.services.interrogations.state import STAGE_LABELS, crack_stage, state_label
from app.services.interrogations.queries import (
    ConversationLine,
    InterrogationView,
    get_interrogation_view,
)
from app.ui.components.character_portrait import CharacterPortrait
from app.ui.components.paper_frame import PaperFrame
from app.ui.worker import AsyncRunner


PROVIDER_LABELS = {
    "openai": "OpenAI",
    "gemini": "Google Gemini",
    "simulated": "symulator offline",
}


class InterrogationPage(QWidget):
    back_requested = Signal()
    turn_saved = Signal()

    def __init__(self, async_runner: AsyncRunner, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.async_runner = async_runner
        self.case_id: UUID | None = None
        self.character_id: UUID | None = None
        self.character_kind: str | None = None
        self.conversation_id: UUID | None = None
        self._busy = False
        self._view_generation = 0

        root = QVBoxLayout(self)
        root.setContentsMargins(40, 20, 40, 24)
        root.setSpacing(16)

        header = QHBoxLayout()
        self.back_button = QPushButton("←  Akta sprawy")
        self.back_button.setObjectName("quietButton")
        self.back_button.clicked.connect(self.back_requested.emit)
        header.addWidget(self.back_button)
        header.addStretch(1)
        self.case_label = QLabel("")
        self.case_label.setObjectName("monoMeta")
        header.addWidget(self.case_label)
        root.addLayout(header)

        body = QHBoxLayout()
        body.setSpacing(28)

        dossier = QFrame()
        dossier.setObjectName("plainSection")
        dossier.setMinimumWidth(220)
        dossier.setMaximumWidth(280)
        dossier_layout = QVBoxLayout(dossier)
        dossier_layout.setContentsMargins(0, 0, 0, 0)
        dossier_layout.setSpacing(10)

        self.person_name = QLabel("Wczytywanie…")
        self.person_name.setObjectName("dossierName")
        self.person_name.setWordWrap(True)
        self.portrait = CharacterPortrait(dossier)
        dossier_layout.addWidget(self.portrait)
        dossier_layout.addWidget(self.person_name)
        self.person_role = QLabel("—")
        self.person_role.setObjectName("caseMeta")
        dossier_layout.addWidget(self.person_role)
        self.person_state = QLabel("Czeka na pierwsze pytanie")
        self.person_state.setObjectName("eyebrow")
        self.person_state.setWordWrap(True)
        dossier_layout.addWidget(self.person_state)

        # How much of their story the character still holds together.
        composure_head = QHBoxLayout()
        composure_title = QLabel("Opanowanie")
        composure_title.setObjectName("sectionLabel")
        composure_head.addWidget(composure_title)
        composure_head.addStretch(1)
        self.stage_badge = QLabel(STAGE_LABELS["calm"])
        self.stage_badge.setObjectName("stageBadge")
        self.stage_badge.setProperty("stage", "calm")
        composure_head.addWidget(self.stage_badge)
        dossier_layout.addLayout(composure_head)
        self.composure_bar = QProgressBar()
        self.composure_bar.setObjectName("composureBar")
        self.composure_bar.setRange(0, 100)
        self.composure_bar.setTextVisible(False)
        self.composure_bar.setFixedHeight(8)
        self.composure_bar.setProperty("stage", "calm")
        self.composure_bar.setAccessibleName("Opanowanie przesłuchiwanej osoby")
        dossier_layout.addWidget(self.composure_bar)
        self.composure_hint = QLabel(
            "Trudne, konkretne pytania i dowody, które dotyczą tej osoby, łamią jej opór. "
            "Gdy zacznie pękać, powie, co wie o sprawcy."
        )
        self.composure_hint.setObjectName("composureHint")
        self.composure_hint.setWordWrap(True)
        dossier_layout.addWidget(self.composure_hint)
        divider = QFrame()
        divider.setObjectName("hairline")
        divider.setFixedHeight(1)
        dossier_layout.addWidget(divider)
        self.person_bio = QLabel("Pobieram lokalnie zapisane akta rozmowy.")
        self.person_bio.setObjectName("dossierBody")
        self.person_bio.setWordWrap(True)
        dossier_layout.addWidget(self.person_bio)
        dossier_layout.addStretch(1)

        self.privacy_notice = QLabel("Rozmowa zostanie zapisana lokalnie w aktach.")
        self.privacy_notice.setObjectName("privacyNote")
        self.privacy_notice.setWordWrap(True)
        self.privacy_notice.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        dossier_layout.addWidget(self.privacy_notice)
        body.addWidget(dossier)

        conversation = QVBoxLayout()
        conversation.setSpacing(12)
        conversation_header = QHBoxLayout()
        conversation_header.setSpacing(12)
        session_label = QLabel("Przesłuchanie")
        session_label.setObjectName("muted")
        conversation_header.addWidget(session_label)
        self.conversation_combo = QComboBox()
        self.conversation_combo.setObjectName("conversationSelector")
        self.conversation_combo.setMinimumWidth(280)
        self.conversation_combo.setAccessibleName("Poprzednie przesłuchania tej postaci")
        self.conversation_combo.currentIndexChanged.connect(self._conversation_changed)
        conversation_header.addWidget(self.conversation_combo)
        self.new_conversation_button = QPushButton("Nowe przesłuchanie")
        self.new_conversation_button.setObjectName("secondaryButton")
        self.new_conversation_button.clicked.connect(self._new_conversation)
        conversation_header.addStretch(1)
        conversation_header.addWidget(self.new_conversation_button)
        conversation.addLayout(conversation_header)

        # The conversation is kept as a typed police record on paper.
        self.protocol = PaperFrame(stamp="POUFNE")
        self.protocol.setObjectName("protocolSheet")
        protocol_layout = QVBoxLayout(self.protocol)
        protocol_layout.setContentsMargins(40, 28, 18, 18)
        protocol_layout.setSpacing(4)
        protocol_head = QHBoxLayout()
        protocol_title = QLabel("Protokół przesłuchania")
        protocol_title.setObjectName("protocolTitle")
        protocol_head.addWidget(protocol_title)
        protocol_head.addStretch(1)
        self.transcript_count = QLabel("Nowa rozmowa")
        self.transcript_count.setObjectName("protocolMeta")
        protocol_head.addWidget(self.transcript_count)
        protocol_head.addSpacing(22)
        protocol_layout.addLayout(protocol_head)
        self.protocol_subject = QLabel("")
        self.protocol_subject.setObjectName("protocolMeta")
        protocol_layout.addWidget(self.protocol_subject)
        protocol_rule = QFrame()
        protocol_rule.setObjectName("protocolRule")
        protocol_rule.setFixedHeight(1)
        protocol_layout.addSpacing(10)
        protocol_layout.addWidget(protocol_rule)
        self.transcript_scroll = QScrollArea()
        self.transcript_scroll.setObjectName("transcriptSurface")
        self.transcript_scroll.setWidgetResizable(True)
        self.transcript_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.transcript_host = QWidget()
        self.transcript_layout = QVBoxLayout(self.transcript_host)
        self.transcript_layout.setContentsMargins(0, 14, 22, 10)
        self.transcript_layout.setSpacing(16)
        self.transcript_layout.addStretch(1)
        self.transcript_scroll.setWidget(self.transcript_host)
        protocol_layout.addWidget(self.transcript_scroll, 1)
        conversation.addWidget(self.protocol, 1)

        input_panel = QFrame()
        input_panel.setObjectName("composerPanel")
        input_layout = QVBoxLayout(input_panel)
        input_layout.setContentsMargins(16, 14, 16, 14)
        input_layout.setSpacing(10)

        evidence_row = QHBoxLayout()
        evidence_row.setSpacing(12)
        evidence_label = QLabel("Pokaż dowód")
        evidence_label.setObjectName("muted")
        evidence_row.addWidget(evidence_label)
        self.evidence_combo = QComboBox()
        self.evidence_combo.setMinimumWidth(230)
        self.evidence_combo.setAccessibleName("Dowód przedstawiany rozmówcy")
        evidence_row.addWidget(self.evidence_combo, 1)
        input_layout.addLayout(evidence_row)

        tactics_row = QHBoxLayout()
        tactics_row.setSpacing(6)
        tactics_label = QLabel("Szybkie pytania")
        tactics_label.setObjectName("muted")
        tactics_row.addWidget(tactics_label)
        self.tactic_buttons: list[QPushButton] = []
        for key, title in (
            ("alibi", "Alibi"),
            ("detail", "Szczegóły"),
            ("evidence", "Wyjaśnij dowód"),
            ("press", "Naciskaj"),
            ("culprit", "Kto to zrobił?"),
        ):
            button = QPushButton(title)
            button.setObjectName("tacticChip")
            button.setProperty("tactic", key)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(lambda _checked=False, value=key: self._use_tactic(value))
            tactics_row.addWidget(button)
            self.tactic_buttons.append(button)
        tactics_row.addStretch(1)
        input_layout.addLayout(tactics_row)

        self.question_input = QPlainTextEdit()
        self.question_input.setObjectName("questionInput")
        self.question_input.setPlaceholderText("Zapytaj o szczegół, alibi lub sprzeczność…")
        self.question_input.setMaximumHeight(94)
        self.question_input.setTabChangesFocus(True)
        input_layout.addWidget(self.question_input)

        send_row = QHBoxLayout()
        self.send_status = QLabel("Ctrl+Enter wysyła pytanie. Protokół zapisuje się w aktach.")
        self.send_status.setObjectName("muted")
        self.send_status.setWordWrap(True)
        send_row.addWidget(self.send_status, 1)
        self.send_button = QPushButton("Zadaj pytanie")
        self.send_button.setObjectName("primaryButton")
        self.send_button.setMinimumWidth(160)
        self.send_button.setMinimumHeight(42)
        self.send_button.clicked.connect(self._send)
        self.send_shortcut = QShortcut(QKeySequence("Ctrl+Return"), self.question_input)
        self.send_shortcut.activated.connect(self._send)
        send_row.addWidget(self.send_button)
        input_layout.addLayout(send_row)
        conversation.addWidget(input_panel)
        body.addLayout(conversation, 1)
        root.addLayout(body, 1)

    def open_interview(
        self,
        case_id: UUID,
        character_id: UUID,
        character_kind: str,
        conversation_id: UUID | None = None,
    ) -> None:
        self._view_generation += 1
        self._busy = False
        self.case_id = case_id
        self.character_id = character_id
        self.character_kind = character_kind
        self.conversation_id = conversation_id
        self.person_name.setText("Wczytywanie akt…")
        self.person_bio.setText("Pobieram lokalnie zapisane akta rozmowy.")
        self.send_button.setEnabled(False)
        self.question_input.setEnabled(False)
        self.new_conversation_button.setEnabled(False)
        self.conversation_combo.setEnabled(False)
        generation = self._view_generation
        self.async_runner.submit(
            lambda: self._load_pair(case_id, character_id, character_kind, conversation_id),
            lambda result: self._show_if_current(generation, result),
            lambda message: self._load_failed_if_current(generation, message),
        )

    @staticmethod
    def _load_pair(
        case_id: UUID,
        character_id: UUID,
        character_kind: str,
        conversation_id: UUID | None,
    ) -> tuple[InterrogationView, AIPreferences]:
        return (
            get_interrogation_view(case_id, character_id, character_kind, conversation_id),
            get_ai_preferences(),
        )

    def _show_if_current(
        self, generation: int, result: tuple[InterrogationView, AIPreferences]
    ) -> None:
        if generation == self._view_generation:
            self._show_interview(result)

    def _load_failed_if_current(self, generation: int, message: str) -> None:
        if generation == self._view_generation:
            self._load_failed(message)

    def _conversation_changed(self, index: int) -> None:
        if index < 0 or self.case_id is None or self.character_id is None or self.character_kind is None:
            return
        conversation_id = self.conversation_combo.itemData(index)
        if conversation_id is None or conversation_id == self.conversation_id:
            return
        self._view_generation += 1
        generation = self._view_generation
        self._busy = False
        self.send_button.setEnabled(False)
        case_id, character_id, kind = self.case_id, self.character_id, self.character_kind

        def load_selected() -> tuple[InterrogationView, AIPreferences]:
            view = get_interrogation_view(case_id, character_id, kind, conversation_id)
            if view.can_continue and view.conversation_status == "paused":
                resume_interrogation(
                    case_id=case_id,
                    character_id=character_id,
                    kind=kind,
                    conversation_id=conversation_id,
                )
                view = get_interrogation_view(case_id, character_id, kind, conversation_id)
            return view, get_ai_preferences()

        self.async_runner.submit(
            load_selected,
            lambda result: self._show_if_current(generation, result),
            lambda message: self._load_failed_if_current(generation, message),
        )

    def _new_conversation(self) -> None:
        if self.case_id is None or self.character_id is None or self.character_kind is None:
            return
        self._view_generation += 1
        generation = self._view_generation
        case_id, character_id, kind = self.case_id, self.character_id, self.character_kind
        self.new_conversation_button.setEnabled(False)
        self.send_button.setEnabled(False)

        def create_and_load() -> tuple[InterrogationView, AIPreferences]:
            conversation_id = start_new_interrogation(case_id, character_id, kind)
            return self._load_pair(case_id, character_id, kind, conversation_id)

        self.async_runner.submit(
            create_and_load,
            lambda result: self._show_if_current(generation, result),
            lambda message: self._load_failed_if_current(generation, message),
        )

    def _show_interview(self, result: tuple[InterrogationView, AIPreferences]) -> None:
        view, preferences = result
        self.conversation_id = view.conversation_id
        self.portrait.set_identity(view.character_name, view.kind)
        self.person_name.setText(view.character_name)
        self.protocol_subject.setText(f"Osoba przesłuchiwana: {view.character_name}, {view.occupation[:1].lower()}{view.occupation[1:]}")
        role = "Podejrzany" if view.kind == "suspect" else "Świadek"
        self.person_role.setText(f"{role}, {view.occupation[:1].lower()}{view.occupation[1:]}")
        self._gender = view.gender
        label = state_label(view.conversation_state)
        label = label[:1].upper() + label[1:]
        self._show_composure(view.conversation_state)
        # The stage badge already says it when the character is cracking.
        stage_text = STAGE_LABELS[crack_stage(view.conversation_state)].casefold()
        self.person_state.setVisible(stage_text not in label.casefold())
        self.person_state.setText(label)
        self.person_bio.setText(view.biography)
        provider_label = PROVIDER_LABELS.get(preferences.preferred_provider, preferences.preferred_provider)
        if preferences.preferred_provider == "simulated":
            self.privacy_notice.setProperty("mode", "offline")
            self.privacy_notice.setText(
                "Tryb offline. Nic nie jest wysyłane przez internet; protokół zostaje na tym komputerze."
            )
        else:
            self.privacy_notice.setProperty("mode", "online")
            self.privacy_notice.setText(
                f"Tryb online: {provider_label}.\n"
                "Pytanie, profil tej osoby, pokazane dowody, jej pamięć i do 12 ostatnich wypowiedzi trafią do dostawcy. "
                "Pozostałe akta i postępy pozostają lokalnie."
            )
        self.privacy_notice.style().unpolish(self.privacy_notice)
        self.privacy_notice.style().polish(self.privacy_notice)

        self.evidence_combo.clear()
        self.evidence_combo.addItem("Nie pokazuj dowodu", None)
        for evidence in view.evidence:
            self.evidence_combo.addItem(f"{evidence.name}  ({evidence.code})", evidence.code)
        blocker = QSignalBlocker(self.conversation_combo)
        self.conversation_combo.clear()
        for item in view.conversations:
            status = {"active": "w toku", "paused": "wstrzymane", "closed": "zamknięte"}[item.status]
            self.conversation_combo.addItem(f"{item.label}, {status}", item.id)
        if not view.conversations:
            self.conversation_combo.addItem("Brak wcześniejszych przesłuchań", None)
        if view.conversation_id is not None:
            selected = self.conversation_combo.findData(view.conversation_id)
            if selected >= 0:
                self.conversation_combo.setCurrentIndex(selected)
        del blocker
        self.conversation_combo.setEnabled(bool(view.conversations))
        self._render_history(view.history, view.character_name)
        self.new_conversation_button.setEnabled(view.can_start_new)
        self.send_button.setEnabled(view.can_continue and view.conversation_id is not None)
        self.question_input.setEnabled(view.can_continue and view.conversation_id is not None)
        for button in self.tactic_buttons:
            button.setEnabled(view.can_continue and view.conversation_id is not None)

    def _show_composure(self, state: dict[str, float]) -> None:
        stage = crack_stage(state)
        composure = round(100 * float(state.get("composure", 1.0)))
        self.composure_bar.setValue(max(0, min(100, composure)))
        self.stage_badge.setText(STAGE_LABELS[stage])
        for widget in (self.composure_bar, self.stage_badge):
            widget.setProperty("stage", stage)
            widget.style().unpolish(widget)
            widget.style().polish(widget)

    def _use_tactic(self, tactic: str) -> None:
        female = getattr(self, "_gender", "") == "female"
        you = "pani" if female else "pan"
        you_acc = "panią" if female else "pana"
        was = "była" if female else "był"
        did = "robiła" if female else "robił"
        questions = {
            "alibi": f"Gdzie dokładnie {you} {was} w chwili zdarzenia i kto może to potwierdzić?",
            "detail": f"Co dokładnie {you} {did} tamtego wieczoru, krok po kroku?",
            "evidence": f"Jak {you} wyjaśni ten dowód? Proszę mi powiedzieć prawdę.",
            "press": f"Nie wierzę w tę wersję. Wiem, że {you} coś ukrywa. Dlaczego {you} kłamie?",
            "culprit": f"Kto {you_acc} zdaniem to zrobił i dlaczego?",
        }
        self.question_input.setPlainText(questions[tactic])
        if tactic == "evidence" and self.evidence_combo.currentData() is None and self.evidence_combo.count() > 1:
            self.evidence_combo.showPopup()
        self.question_input.setFocus()
        cursor = self.question_input.textCursor()
        cursor.movePosition(cursor.MoveOperation.End)
        self.question_input.setTextCursor(cursor)

    def _render_history(self, history: tuple[ConversationLine, ...], character_name: str) -> None:
        self._clear_transcript()
        self.transcript_count.setText(f"Wypowiedzi: {len(history)}" if history else "Nowa rozmowa")
        if not history:
            empty = QLabel("Protokół jest pusty. Zacznij od pytania o wieczór zdarzenia.")
            empty.setObjectName("protocolEmpty")
            empty.setWordWrap(True)
            self.transcript_layout.insertWidget(0, empty)
            return
        surname = character_name.split()[-1] if character_name.split() else character_name
        for line in history:
            entry = QFrame()
            entry.setObjectName("protocolEntry")
            entry.setProperty("speaker", line.speaker)
            row = QHBoxLayout(entry)
            row.setContentsMargins(0, 0, 0, 0)
            row.setSpacing(18)
            # Typed records name the speaker in capitals, as a real protocol would.
            who = "DETEKTYW" if line.speaker == "detective" else "ADNOTACJA" if line.speaker == "system" else surname.upper()
            speaker = QLabel(f"{who}:")
            speaker.setObjectName("protocolSpeaker")
            speaker.setProperty("speaker", line.speaker)
            speaker.setFixedWidth(128)
            speaker.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
            row.addWidget(speaker, 0, Qt.AlignmentFlag.AlignTop)
            text = QVBoxLayout()
            text.setSpacing(3)
            body = QLabel(line.content)
            body.setObjectName("protocolText")
            body.setWordWrap(True)
            body.setMaximumWidth(720)
            body.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            text.addWidget(body)
            timestamp = QLabel(line.created_at)
            timestamp.setObjectName("protocolTime")
            text.addWidget(timestamp)
            row.addLayout(text, 1)
            self.transcript_layout.insertWidget(self.transcript_layout.count() - 1, entry)
        self.transcript_scroll.verticalScrollBar().setValue(
            self.transcript_scroll.verticalScrollBar().maximum()
        )

    def _clear_transcript(self) -> None:
        while self.transcript_layout.count() > 1:
            item = self.transcript_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

    def _send(self) -> None:
        if self._busy or self.case_id is None or self.character_id is None or self.character_kind is None:
            return
        question = self.question_input.toPlainText().strip()
        if self.conversation_id is None:
            self.send_status.setText("Utwórz najpierw nowe przesłuchanie.")
            return
        if not question:
            self.send_status.setText("Wpisz pytanie przed wysłaniem.")
            return
        if len(question) > 1200:
            self.send_status.setText("Pytanie może zawierać najwyżej 1200 znaków.")
            return

        selected_evidence = self.evidence_combo.currentData()
        evidence_code = str(selected_evidence) if selected_evidence else None
        case_id = self.case_id
        character_id = self.character_id
        character_kind = self.character_kind
        conversation_id = self.conversation_id
        generation = self._view_generation
        self._busy = True
        self.send_button.setEnabled(False)
        self.send_button.setText("Czekam na odpowiedź…")
        self.send_status.setText("Przygotowuję odpowiedź. Okno nie blokuje pracy aplikacji.")

        def ask() -> InterrogationTurn:
            orchestrator = build_ai_orchestrator(get_ai_preferences())
            return asyncio.run(
                ask_character(
                    case_id=case_id,
                    character_id=character_id,
                    character_kind=character_kind,
                    question=question,
                    presented_evidence_code=evidence_code,
                    orchestrator=orchestrator,
                    interrogation_id=conversation_id,
                )
            )

        self.async_runner.submit(
            ask,
            lambda turn: self._turn_saved_if_current(generation, turn),
            lambda message: self._send_failed_if_current(generation, message),
        )

    def _turn_saved_if_current(self, generation: int, turn: InterrogationTurn) -> None:
        if generation == self._view_generation:
            self._turn_saved(turn)

    def _send_failed_if_current(self, generation: int, message: str) -> None:
        if generation == self._view_generation:
            self._send_failed(message)

    def _turn_saved(self, turn: InterrogationTurn) -> None:
        self._busy = False
        self.send_button.setEnabled(True)
        self.send_button.setText("Zadaj pytanie")
        self.question_input.clear()
        token_info = (
            f" · {turn.input_tokens + turn.output_tokens} tokenów"
            if (turn.input_tokens or turn.output_tokens) and turn.provider != "simulated"
            else ""
        )
        self.send_status.setText(
            turn.notice or f"Zapisano w lokalnych aktach  ·  {turn.provider} / {turn.model}{token_info}"
        )
        if turn.stage_changed:
            self.send_status.setText(
                f"{STAGE_LABELS[turn.stage]}! " + self.send_status.text()
            )
        self.send_status.setObjectName("statusGood" if not turn.notice else "statusInfo")
        self.send_status.style().unpolish(self.send_status)
        self.send_status.style().polish(self.send_status)
        self.turn_saved.emit()
        case_id, character_id, character_kind = self.case_id, self.character_id, self.character_kind
        if case_id and character_id and character_kind:
            self.conversation_id = turn.interrogation_id
            self._view_generation += 1
            generation = self._view_generation
            self.async_runner.submit(
                lambda: self._load_pair(
                    case_id, character_id, character_kind, turn.interrogation_id
                ),
                lambda result: self._show_if_current(generation, result),
                lambda message: self._load_failed_if_current(generation, message),
            )

    def _load_failed(self, message: str) -> None:
        self.send_button.setEnabled(self.conversation_id is not None)
        self.new_conversation_button.setEnabled(True)
        self.send_status.setText(message)
        self.send_status.setObjectName("statusBad")
        self.send_status.style().unpolish(self.send_status)
        self.send_status.style().polish(self.send_status)

    def _send_failed(self, message: str) -> None:
        self._busy = False
        self.send_button.setEnabled(True)
        self.send_button.setText("Spróbuj ponownie")
        self.send_status.setText(message)
        self.send_status.setObjectName("statusBad")
        self.send_status.style().unpolish(self.send_status)
        self.send_status.style().polish(self.send_status)
