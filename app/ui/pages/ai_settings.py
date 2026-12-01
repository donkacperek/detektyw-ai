from __future__ import annotations

import asyncio

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)
from pydantic import ValidationError

from app.ai.settings import (
    AIPreferences,
    ProviderName,
    build_provider,
    get_ai_preferences,
    save_ai_preferences,
)
from app.security.api_keys import delete_api_key, get_api_key, store_api_key
from app.ui.worker import AsyncRunner


PROVIDERS: tuple[tuple[str, ProviderName], ...] = (
    ("OpenAI", "openai"),
    ("Google Gemini", "gemini"),
    ("Symulator offline", "simulated"),
)
PAID_PROVIDERS: tuple[tuple[str, str], ...] = (
    ("OpenAI", "openai"),
    ("Google Gemini", "gemini"),
)
DEFAULT_MODELS = {
    "openai": "gpt-4.1-mini",
    "gemini": "gemini-3.5-flash-lite",
    "simulated": "offline-simulator",
}


class AISettingsPage(QWidget):
    def __init__(self, async_runner: AsyncRunner, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.async_runner = async_runner

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        scroll = QScrollArea()
        scroll.setObjectName("settingsScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        host = QWidget()
        root = QVBoxLayout(host)
        root.setContentsMargins(34, 26, 34, 30)
        root.setSpacing(16)
        scroll.setWidget(host)
        outer.addWidget(scroll)

        title = QLabel("Ustawienia AI")
        title.setObjectName("pageTitle")
        root.addWidget(title)
        description = QLabel(
            "Wybierz model przesłuchań i ustaw jego limity. Klucze API przechowuje systemowy magazyn Windows."
        )
        description.setObjectName("muted")
        description.setWordWrap(True)
        root.addWidget(description)

        connection_panel = self._panel(root, "Dostawca i połączenie")
        connection_form = QFormLayout()
        connection_form.setHorizontalSpacing(16)
        connection_form.setVerticalSpacing(12)
        connection_panel.addLayout(connection_form)

        self.provider_combo = QComboBox()
        for label, code in PROVIDERS:
            self.provider_combo.addItem(label, code)
        self.provider_combo.setCurrentIndex(self.provider_combo.findData("simulated"))
        self._last_provider = None
        connection_form.addRow("Dostawca", self.provider_combo)

        model_row = QHBoxLayout()
        self.model_combo = QComboBox()
        self.model_combo.setEditable(True)
        self.model_combo.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.model_combo.setMinimumWidth(300)
        self.model_button = QPushButton("Pobierz modele")
        self.model_button.clicked.connect(self._load_models)
        model_row.addWidget(self.model_combo, 1)
        model_row.addWidget(self.model_button)
        connection_form.addRow("Model", model_row)

        self.key_input = QLineEdit()
        self.key_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.key_input.setPlaceholderText("Wklej klucz API; pole zostanie wyczyszczone po zapisie")
        key_row = QHBoxLayout()
        key_row.addWidget(self.key_input, 1)
        self.save_key_button = QPushButton("Zapisz klucz")
        self.save_key_button.clicked.connect(self._store_key)
        key_row.addWidget(self.save_key_button)
        connection_form.addRow("Klucz API", key_row)

        key_actions = QHBoxLayout()
        self.key_status = QLabel("Klucz nie jest wymagany w trybie symulowanym.")
        self.key_status.setObjectName("muted")
        key_actions.addWidget(self.key_status, 1)
        self.delete_key_button = QPushButton("Usuń klucz")
        self.delete_key_button.clicked.connect(self._delete_key)
        key_actions.addWidget(self.delete_key_button)
        self.test_button = QPushButton("Sprawdź połączenie")
        self.test_button.clicked.connect(self._test_connection)
        key_actions.addWidget(self.test_button)
        connection_form.addRow("Status", key_actions)

        self.connection_status = QLabel("Połączenie nie było jeszcze sprawdzane.")
        self.connection_status.setObjectName("muted")
        self.connection_status.setWordWrap(True)
        connection_panel.addWidget(self.connection_status)

        privacy = QLabel(
            "Przesłuchanie online wysyła do wybranego dostawcy pytanie, profil przesłuchiwanej osoby, "
            "wybrany dowód, pamięć tej postaci i do 12 ostatnich wiadomości. Pozostałe akta, notatki i postępy zostają lokalnie. "
            "Klucz API pozostaje w systemowym magazynie Windows, poza PostgreSQL. Symulator jest wyłącznie "
            "trybem testowym i nie prowadzi prawdziwych rozmów."
        )
        privacy.setObjectName("privacySettingsNote")
        privacy.setWordWrap(True)
        connection_panel.addWidget(privacy)
        fallback_panel = self._panel(root, "Awaryjny dostawca")
        fallback_form = QFormLayout()
        fallback_form.setHorizontalSpacing(16)
        fallback_form.setVerticalSpacing(10)
        fallback_panel.addLayout(fallback_form)
        self.fallback_enabled = QCheckBox("Użyj drugiego dostawcy przy chwilowej awarii, limicie lub błędzie serwera")
        fallback_form.addRow(self.fallback_enabled)

        fallback_row = QHBoxLayout()
        self.fallback_provider = QComboBox()
        for label, code in PAID_PROVIDERS:
            self.fallback_provider.addItem(label, code)
        self.fallback_model = QComboBox()
        self.fallback_model.setEditable(True)
        self.fallback_model.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.fallback_model.lineEdit().setPlaceholderText("Wybierz model drugiego dostawcy")
        fallback_row.addWidget(self.fallback_provider)
        fallback_row.addWidget(self.fallback_model, 1)
        self.fallback_models_button = QPushButton("Pobierz modele")
        self.fallback_models_button.clicked.connect(self._load_fallback_models)
        fallback_row.addWidget(self.fallback_models_button)
        fallback_form.addRow("Dostawca i model", fallback_row)

        limits_panel = self._panel(root, "Limity rozmowy")
        limits_form = QFormLayout()
        limits_panel.addLayout(limits_form)
        self.token_limit = QSpinBox()
        self.token_limit.setRange(100, 4096)
        self.token_limit.setSingleStep(100)
        self.token_limit.setSuffix(" tokenów")
        limits_form.addRow("Maksymalna długość odpowiedzi", self.token_limit)
        self.request_limit = QSpinBox()
        self.request_limit.setRange(1, 500)
        self.request_limit.setSuffix(" zapytań")
        limits_form.addRow("Maksymalne zapytania na rozmowę", self.request_limit)
        footer = QHBoxLayout()
        footer.addStretch(1)
        self.save_settings_button = QPushButton("Zapisz ustawienia AI")
        self.save_settings_button.setObjectName("primaryButton")
        self.save_settings_button.clicked.connect(self._save_preferences)
        footer.addWidget(self.save_settings_button)
        root.addLayout(footer)
        root.addStretch(1)

        self.provider_combo.currentIndexChanged.connect(self._provider_changed)
        self.fallback_enabled.toggled.connect(self._fallback_changed)
        self._provider_changed()
        self._fallback_changed(self.fallback_enabled.isChecked())

    @staticmethod
    def _panel(parent_layout: QVBoxLayout, title: str) -> QVBoxLayout:
        frame = QFrame()
        frame.setObjectName("panel")
        layout = QVBoxLayout(frame)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(12)
        label = QLabel(title)
        label.setObjectName("sectionLabel")
        layout.addWidget(label)
        parent_layout.addWidget(frame)
        return layout

    def reload(self) -> None:
        self.async_runner.submit(get_ai_preferences, self._load_preferences, self._show_error)

    def _load_preferences(self, preferences: AIPreferences) -> None:
        index = self.provider_combo.findData(preferences.preferred_provider)
        if index >= 0:
            self.provider_combo.setCurrentIndex(index)
        self.model_combo.clear()
        self.model_combo.addItem(preferences.preferred_model)
        self.model_combo.setCurrentText(preferences.preferred_model)
        self.fallback_enabled.setChecked(preferences.fallback_enabled)
        if preferences.fallback_provider:
            fallback_index = self.fallback_provider.findData(preferences.fallback_provider)
            if fallback_index >= 0:
                self.fallback_provider.setCurrentIndex(fallback_index)
        self.fallback_model.setCurrentText(preferences.fallback_model or "")
        self.token_limit.setValue(preferences.max_output_tokens)
        self.request_limit.setValue(preferences.max_requests_per_interrogation)
        self._provider_changed()
        self._refresh_key_status()

    def _provider_changed(self, *_args: object) -> None:
        provider = self._provider_code()
        if provider != self._last_provider:
            self.key_input.clear()
            self._last_provider = provider
            model = DEFAULT_MODELS[provider]
            self.model_combo.clear()
            self.model_combo.addItem(model)
            self.model_combo.setCurrentText(model)
        requires_key = provider != "simulated"
        for widget in (self.key_input, self.save_key_button, self.delete_key_button, self.test_button):
            widget.setEnabled(requires_key)
        self.model_button.setEnabled(True)
        if not requires_key:
            self.key_status.setText("Tryb testowy offline — nie generuje dialogów.")
            if not self.model_combo.currentText():
                self.model_combo.addItem(DEFAULT_MODELS["simulated"])
            self.model_combo.setCurrentText("offline-simulator")
        else:
            self._refresh_key_status()

    def _fallback_changed(self, enabled: bool) -> None:
        for widget in (self.fallback_provider, self.fallback_model, self.fallback_models_button):
            widget.setEnabled(enabled)

    def _provider_code(self) -> ProviderName:
        return self.provider_combo.currentData()

    def _store_key(self) -> None:
        provider = self._provider_code()
        key = self.key_input.text()
        if provider == "simulated":
            self.connection_status.setText("Tryb symulowany nie używa klucza API.")
            return
        if not key.strip():
            self.connection_status.setText("Wklej klucz API przed zapisem.")
            return
        try:
            store_api_key(provider, key)
        except Exception as exc:
            self.connection_status.setText(f"Nie udało się zapisać klucza ({type(exc).__name__}).")
            return
        self.key_input.clear()
        self._refresh_key_status()
        self.connection_status.setText("Klucz zapisano w systemowym magazynie poświadczeń.")

    def _delete_key(self) -> None:
        provider = self._provider_code()
        if provider == "simulated":
            return
        try:
            delete_api_key(provider)
        except Exception as exc:
            self.connection_status.setText(f"Nie udało się usunąć klucza ({type(exc).__name__}).")
            return
        self._refresh_key_status()
        self.connection_status.setText("Usunięto lokalny klucz API.")

    def _refresh_key_status(self) -> None:
        provider = self._provider_code()
        if provider == "simulated":
            self.key_status.setText("Tryb testowy offline — nie generuje dialogów.")
            return
        try:
            present = bool(get_api_key(provider))
        except Exception as exc:
            self.key_status.setText(f"Systemowy magazyn kluczy jest niedostępny ({type(exc).__name__}).")
            return
        self.key_status.setText(
            "Klucz zapisany w systemie Windows." if present else "Nie zapisano klucza API."
        )

    def _load_models(self) -> None:
        provider = self._provider_code()
        model = self.model_combo.currentText().strip() or "model"
        self.connection_status.setText("Pobieram listę modeli…")
        self.model_button.setEnabled(False)
        self.async_runner.submit(
            lambda: asyncio.run(build_provider(provider, model).list_models()),
            self._models_loaded,
            self._provider_failed,
        )

    def _models_loaded(self, models: list[str]) -> None:
        self.model_button.setEnabled(True)
        selected = self.model_combo.currentText().strip()
        self.model_combo.clear()
        self.model_combo.addItems(models)
        if selected in models:
            self.model_combo.setCurrentText(selected)
        elif models:
            self.model_combo.setCurrentIndex(0)
        if self._provider_code() == "simulated":
            self.connection_status.setText("Symulator offline jest gotowy; nie łączy się z API.")
        else:
            self.connection_status.setText(f"Połączenie działa. Dostępne modele: {len(models)}.")

    def _test_connection(self) -> None:
        self._load_models()

    def _load_fallback_models(self) -> None:
        provider = self.fallback_provider.currentData()
        model = self.fallback_model.currentText().strip() or "model"
        self.connection_status.setText("Sprawdzam dostawcę awaryjnego…")
        self.fallback_models_button.setEnabled(False)
        self.async_runner.submit(
            lambda: asyncio.run(build_provider(provider, model).list_models()),
            self._fallback_models_loaded,
            self._provider_failed,
        )

    def _fallback_models_loaded(self, models: list[str]) -> None:
        self.fallback_models_button.setEnabled(True)
        selected = self.fallback_model.currentText().strip()
        self.fallback_model.clear()
        self.fallback_model.addItems(models)
        if selected in models:
            self.fallback_model.setCurrentText(selected)
        elif models:
            self.fallback_model.setCurrentIndex(0)
        self.connection_status.setText(f"Dostawca awaryjny odpowiada. Dostępne modele: {len(models)}.")

    def _provider_failed(self, message: str) -> None:
        self.model_button.setEnabled(True)
        self.fallback_models_button.setEnabled(self.fallback_enabled.isChecked())
        self.connection_status.setText(message)
        self.connection_status.setObjectName("statusBad")
        self.connection_status.style().unpolish(self.connection_status)
        self.connection_status.style().polish(self.connection_status)

    def _save_preferences(self) -> None:
        try:
            preferences = AIPreferences(
                preferred_provider=self._provider_code(),
                preferred_model=self.model_combo.currentText().strip(),
                fallback_enabled=self.fallback_enabled.isChecked(),
                fallback_provider=self.fallback_provider.currentData()
                if self.fallback_enabled.isChecked()
                else None,
                fallback_model=self.fallback_model.currentText().strip()
                if self.fallback_enabled.isChecked()
                else None,
                max_output_tokens=self.token_limit.value(),
                max_requests_per_interrogation=self.request_limit.value(),
            )
        except ValidationError as exc:
            self.connection_status.setText(str(exc.errors()[0].get("msg", "Nieprawidłowe ustawienia.")))
            return
        self.save_settings_button.setEnabled(False)
        self.connection_status.setText("Zapisuję preferencje lokalnie…")
        self.async_runner.submit(
            lambda: save_ai_preferences(preferences),
            self._preferences_saved,
            self._show_error,
        )

    def _preferences_saved(self, _result: object) -> None:
        self.save_settings_button.setEnabled(True)
        self.connection_status.setObjectName("statusGood")
        self.connection_status.setText("Zapisano preferencje AI lokalnie.")
        self.connection_status.style().unpolish(self.connection_status)
        self.connection_status.style().polish(self.connection_status)

    def _show_error(self, message: str) -> None:
        self.save_settings_button.setEnabled(True)
        self.connection_status.setText(message)
        self.connection_status.setObjectName("statusBad")
        self.connection_status.style().unpolish(self.connection_status)
        self.connection_status.style().polish(self.connection_status)
