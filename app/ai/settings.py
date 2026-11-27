from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator
from sqlalchemy import select

from app.ai.base import AIProvider
from app.ai.errors import AIConfigurationError
from app.ai.gemini_provider import GeminiProvider
from app.ai.openai_provider import OpenAIProvider
from app.ai.orchestrator import AIOrchestrator
from app.ai.simulated_provider import SimulatedProvider
from app.database.models import Setting
from app.database.session import SessionLocal
from app.security.api_keys import get_api_key


ProviderName = Literal["openai", "gemini", "simulated"]
AI_PREFERENCES_KEY = "ai.provider_preferences"


class AIPreferences(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    preferred_provider: ProviderName = "simulated"
    preferred_model: str = Field(default="offline-simulator", min_length=1, max_length=160)
    fallback_enabled: bool = False
    fallback_provider: Literal["openai", "gemini"] | None = None
    fallback_model: str | None = Field(default=None, min_length=1, max_length=160)
    max_output_tokens: int = Field(default=700, ge=1, le=4096)
    max_requests_per_interrogation: int = Field(default=50, ge=1, le=500)
    timeout_seconds: float = Field(default=35.0, ge=5.0, le=120.0)
    max_input_characters: int = Field(default=24_000, ge=1_000, le=100_000)

    @model_validator(mode="after")
    def validate_provider_pair(self) -> AIPreferences:
        if self.preferred_provider == "simulated" and self.fallback_enabled:
            raise ValueError("Tryb symulowany nie korzysta z automatycznego fallbacku")
        if self.fallback_enabled:
            if self.fallback_provider is None or not self.fallback_model:
                raise ValueError("Wybierz dostawcę i model fallbacku")
            if self.fallback_provider == self.preferred_provider:
                raise ValueError("Dostawca fallbacku musi być inny od preferowanego")
        return self


def get_ai_preferences() -> AIPreferences:
    with SessionLocal() as session:
        record = session.scalar(select(Setting).where(Setting.key == AI_PREFERENCES_KEY))
        if record is None:
            return AIPreferences()
        try:
            return AIPreferences.model_validate(record.value)
        except ValidationError as exc:
            raise AIConfigurationError(
                "Zapisane ustawienia AI są nieprawidłowe. Otwórz ustawienia i zapisz je ponownie."
            ) from exc


def save_ai_preferences(preferences: AIPreferences) -> None:
    with SessionLocal.begin() as session:
        record = session.scalar(select(Setting).where(Setting.key == AI_PREFERENCES_KEY))
        value = preferences.model_dump(mode="json")
        if record is None:
            session.add(Setting(key=AI_PREFERENCES_KEY, value=value))
        else:
            record.value = value


def build_provider(
    provider: ProviderName,
    model: str,
    *,
    timeout_seconds: float = 35.0,
    max_input_characters: int = 24_000,
    require_key: bool = True,
) -> AIProvider:
    if provider == "simulated":
        return SimulatedProvider(model=model)
    api_key = get_api_key(provider)
    if not api_key and require_key:
        raise AIConfigurationError(
            f"Brak klucza API dla {provider}. Dodaj go w ustawieniach."
        )
    provider_type = OpenAIProvider if provider == "openai" else GeminiProvider
    return provider_type(
        api_key=api_key,
        model=model,
        timeout_seconds=timeout_seconds,
        max_input_characters=max_input_characters,
    )


def build_ai_orchestrator(preferences: AIPreferences | None = None) -> AIOrchestrator:
    selected = preferences or get_ai_preferences()
    preferred = build_provider(
        selected.preferred_provider,
        selected.preferred_model,
        timeout_seconds=selected.timeout_seconds,
        max_input_characters=selected.max_input_characters,
    )
    fallback = None
    if selected.fallback_enabled and selected.fallback_provider and selected.fallback_model:
        fallback = build_provider(
            selected.fallback_provider,
            selected.fallback_model,
            timeout_seconds=selected.timeout_seconds,
            max_input_characters=selected.max_input_characters,
            require_key=False,
        )
    return AIOrchestrator(preferred, fallback, fallback_enabled=selected.fallback_enabled)
