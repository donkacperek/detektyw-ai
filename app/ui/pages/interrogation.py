from __future__ import annotations

import asyncio
from uuid import UUID

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from app.ai.settings import AIPreferences, build_ai_orchestrator, get_ai_preferences
from app.services.interrogations.interview import InterrogationTurn, ask_character
from app.services.interrogations.queries import (
    ConversationLine,
    InterrogationView,
    get_interrogation_view,
)
from app.ui.components.character_portrait import CharacterPortrait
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
        self._busy = False

        root = QVBoxLayout(self)
        root.setContentsMargins(36, 18, 36, 24)
        root.setSpacing(14)

        header = QHBoxLayout()
        self.back_button = QPushButton("←  Wróć do akt")
        self.back_button.setObjectName("quietButton")
        self.back_button.clicked.connect(self.back_requested.emit)
        header.addWidget(self.back_button)
        header.addStretch(1)
        self.case_label = QLabel("AKTA ŚLEDCZE  /  PRZESŁUCHANIE")
        self.case_label.setObjectName("eyebrow")
        header.addWidget(self.case_label)
        root.addLayout(header)

        body = QHBoxLayout()
        body.setSpacing(16)

        dossier = QFrame()
        dossier.setObjectName("dossierPanel")
        dossier.setMinimumWidth(220)
        dossier.setMaximumWidth(285)
        dossier_layout = QVBoxLayout(dossier)
        dossier_layout.setContentsMargins(18, 20, 18, 18)
        dossier_layout.setSpacing(12)

        dossier_label = QLabel("KARTA OSOBY")
        dossier_label.setObjectName("eyebrow")
        dossier_layout.addWidget(dossier_label)
        self.person_name = QLabel("Wczytywanie…")
        self.person_name.setObjectName("dossierName")
        self.person_name.setWordWrap(True)
        self.portrait = CharacterPortrait(dossier)
        dossier_layout.addWidget(self.portrait)
        dossier_layout.addWidget(self.person_name)
        self.person_role = QLabel("—")
        self.person_role.setObjectName("caseMeta")
        dossier_layout.addWidget(self.person_role)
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
        conversation.setSpacing(10)
        conversation_header = QHBoxLayout()
        transcript_title = QLabel("Protokół rozmowy")
        transcript_title.setObjectName("panelTitle")
        conversation_header.addWidget(transcript_title)
        conversation_header.addStretch(1)
        self.transcript_count = QLabel("NOWA ROZMOWA")
        self.transcript_count.setObjectName("eyebrow")
        conversation_header.addWidget(self.transcript_count)
        conversation.addLayout(conversation_header)

        self.transcript_scroll = QScrollArea()
        self.transcript_scroll.setObjectName("transcriptSurface")
        self.transcript_scroll.setWidgetResizable(True)
        self.transcript_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.transcript_host = QWidget()
        self.transcript_layout = QVBoxLayout(self.transcript_host)
        self.transcript_layout.setContentsMargins(12, 14, 12, 14)
        self.transcript_layout.setSpacing(10)
        self.transcript_layout.addStretch(1)
        self.transcript_scroll.setWidget(self.transcript_host)
        conversation.addWidget(self.transcript_scroll, 1)

        input_panel = QFrame()
        input_panel.setObjectName("composerPanel")
        input_layout = QVBoxLayout(input_panel)
        input_layout.setContentsMargins(14, 12, 14, 12)
        input_layout.setSpacing(9)

        evidence_row = QHBoxLayout()
        evidence_label = QLabel("POKAŻ DOWÓD")
        evidence_label.setObjectName("eyebrow")
        evidence_row.addWidget(evidence_label)
        self.evidence_combo = QComboBox()
        self.evidence_combo.setMinimumWidth(230)
        self.evidence_combo.setAccessibleName("Dowód przedstawiany rozmówcy")
        evidence_row.addWidget(self.evidence_combo, 1)
        input_layout.addLayout(evidence_row)

        self.question_input = QPlainTextEdit()
        self.question_input.setObjectName("questionInput")
        self.question_input.setPlaceholderText("Zapytaj o szczegół, alibi lub sprzeczność…")
        self.question_input.setMaximumHeight(94)
        self.question_input.setTabChangesFocus(True)
        input_layout.addWidget(self.question_input)

        send_row = QHBoxLayout()
        self.send_status = QLabel("Ctrl + Enter wysyła pytanie  ·  protokół zapisuje się w aktach")
        self.send_status.setObjectName("muted")
        self.send_status.setWordWrap(True)
        send_row.addWidget(self.send_status, 1)
        self.send_button = QPushButton("ZADAJ PYTANIE  →")
        self.send_button.setObjectName("primaryButton")
        self.send_button.setMinimumWidth(174)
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
    ) -> None:
        self.case_id = case_id
        self.character_id = character_id
        self.character_kind = character_kind
        self.person_name.setText("Wczytywanie akt…")
        self.person_bio.setText("Pobieram lokalnie zapisane akta rozmowy.")
        self.send_button.setEnabled(False)
        self.async_runner.submit(
            lambda: (
                get_interrogation_view(case_id, character_id, character_kind),
                get_ai_preferences(),
            ),
            self._show_interview,
            self._load_failed,
        )

    def _show_interview(self, result: tuple[InterrogationView, AIPreferences]) -> None:
        view, preferences = result
        self.portrait.set_identity(view.character_name, view.kind)
        self.person_name.setText(view.character_name)
        role = "Podejrzany" if view.kind == "suspect" else "Świadek"
        self.person_role.setText(f"{role.upper()}  ·  {view.occupation}")
        self.person_bio.setText(view.biography)
        provider_label = PROVIDER_LABELS.get(preferences.preferred_provider, preferences.preferred_provider)
        if preferences.preferred_provider == "simulated":
            self.privacy_notice.setProperty("mode", "offline")
            self.privacy_notice.setText(
                "TRYB OFFLINE\nNic nie jest wysyłane przez internet. Protokół rozmowy zostaje na tym komputerze."
            )
        else:
            self.privacy_notice.setProperty("mode", "online")
            self.privacy_notice.setText(
                f"TRYB ONLINE  ·  {provider_label.upper()}\n"
                "Pytanie, profil tej osoby, wybrany dowód i do 10 ostatnich wypowiedzi trafią do dostawcy. "
                "Pozostałe akta i postępy pozostają lokalnie."
            )
        self.privacy_notice.style().unpolish(self.privacy_notice)
        self.privacy_notice.style().polish(self.privacy_notice)

        self.evidence_combo.clear()
        self.evidence_combo.addItem("Nie pokazuj dowodu", None)
        for evidence in view.evidence:
            self.evidence_combo.addItem(f"{evidence.code}  ·  {evidence.name}", evidence.code)
        self._render_history(view.history, view.character_name)
        self.send_button.setEnabled(True)

    def _render_history(self, history: tuple[ConversationLine, ...], character_name: str) -> None:
        self._clear_transcript()
        self.transcript_count.setText(f"{len(history):02d} WIADOMOŚCI" if history else "NOWA ROZMOWA")
        if not history:
            empty = QLabel("Protokół jest pusty. Zacznij od pytania o wieczór zdarzenia.")
            empty.setObjectName("emptyTranscript")
            empty.setWordWrap(True)
            self.transcript_layout.insertWidget(0, empty)
            return
        for line in history:
            bubble = QFrame()
            bubble.setObjectName("messageBubble")
            bubble.setProperty("speaker", line.speaker)
            bubble.setMaximumWidth(760)
            content = QVBoxLayout(bubble)
            content.setContentsMargins(14, 11, 14, 10)
            content.setSpacing(5)
            speaker = QLabel("DETEKTYW" if line.speaker == "detective" else character_name.upper())
            speaker.setObjectName("messageSpeaker")
            body = QLabel(line.content)
            body.setObjectName("messageBody")
            body.setWordWrap(True)
            body.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            timestamp = QLabel(line.created_at)
            timestamp.setObjectName("messageTime")
            content.addWidget(speaker)
            content.addWidget(body)
            content.addWidget(timestamp, 0, Qt.AlignmentFlag.AlignRight)
            row = QHBoxLayout()
            if line.speaker == "detective":
                row.addStretch(1)
                row.addWidget(bubble)
            else:
                row.addWidget(bubble)
                row.addStretch(1)
            row_container = QWidget()
            row_container.setLayout(row)
            self.transcript_layout.insertWidget(self.transcript_layout.count() - 1, row_container)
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
        self._busy = True
        self.send_button.setEnabled(False)
        self.send_button.setText("CZEKAJ…")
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
                )
            )

        self.async_runner.submit(ask, self._turn_saved, self._send_failed)

    def _turn_saved(self, turn: InterrogationTurn) -> None:
        self._busy = False
        self.send_button.setEnabled(True)
        self.send_button.setText("ZADAJ PYTANIE  →")
        self.question_input.clear()
        token_info = (
            f" · {turn.input_tokens + turn.output_tokens} tokenów"
            if (turn.input_tokens or turn.output_tokens) and turn.provider != "simulated"
            else ""
        )
        self.send_status.setText(
            turn.notice or f"Zapisano w lokalnych aktach  ·  {turn.provider} / {turn.model}{token_info}"
        )
        self.send_status.setObjectName("statusGood" if not turn.notice else "statusInfo")
        self.send_status.style().unpolish(self.send_status)
        self.send_status.style().polish(self.send_status)
        self.turn_saved.emit()
        case_id, character_id, character_kind = self.case_id, self.character_id, self.character_kind
        if case_id and character_id and character_kind:
            self.async_runner.submit(
                lambda: (
                    get_interrogation_view(case_id, character_id, character_kind),
                    get_ai_preferences(),
                ),
                self._show_interview,
                self._load_failed,
            )

    def _load_failed(self, message: str) -> None:
        self.send_button.setEnabled(True)
        self.send_status.setText(message)
        self.send_status.setObjectName("statusBad")
        self.send_status.style().unpolish(self.send_status)
        self.send_status.style().polish(self.send_status)

    def _send_failed(self, message: str) -> None:
        self._busy = False
        self.send_button.setEnabled(True)
        self.send_button.setText("SPRÓBUJ PONOWNIE")
        self.send_status.setText(message)
        self.send_status.setObjectName("statusBad")
        self.send_status.style().unpolish(self.send_status)
        self.send_status.style().polish(self.send_status)
