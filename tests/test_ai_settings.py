import pytest
from pydantic import ValidationError
from sqlalchemy import delete, select

from app.ai.settings import AIPreferences, AI_PREFERENCES_KEY, get_ai_preferences, save_ai_preferences
from app.database.models import Setting
from app.database.session import SessionLocal
from app.security import api_keys


def test_ai_preferences_reject_same_preferred_and_fallback_provider():
    with pytest.raises(ValidationError, match="musi być inny"):
        AIPreferences(
            preferred_provider="openai",
            preferred_model="model-a",
            fallback_enabled=True,
            fallback_provider="openai",
            fallback_model="model-b",
        )


def test_ai_preferences_store_only_provider_configuration_not_api_keys():
    previous = None
    with SessionLocal() as session:
        existing = session.scalar(select(Setting).where(Setting.key == AI_PREFERENCES_KEY))
        previous = dict(existing.value) if existing is not None else None

    try:
        preferences = AIPreferences(
            preferred_provider="gemini",
            preferred_model="gemini-example",
            fallback_enabled=False,
        )
        save_ai_preferences(preferences)
        loaded = get_ai_preferences()
        assert loaded == preferences
        assert "api_key" not in loaded.model_dump()
    finally:
        with SessionLocal.begin() as session:
            existing = session.scalar(select(Setting).where(Setting.key == AI_PREFERENCES_KEY))
            if previous is None:
                session.execute(delete(Setting).where(Setting.key == AI_PREFERENCES_KEY))
            elif existing is not None:
                existing.value = previous


def test_api_keys_use_keyring_and_never_return_from_database(monkeypatch):
    vault: dict[tuple[str, str], str] = {}
    monkeypatch.setattr(api_keys, "set_password", lambda service, user, key: vault.__setitem__((service, user), key))
    monkeypatch.setattr(api_keys, "get_password", lambda service, user: vault.get((service, user)))
    monkeypatch.setattr(api_keys, "delete_password", lambda service, user: vault.pop((service, user)))

    api_keys.store_api_key("OPENAI", "test-key-not-real-123")
    assert api_keys.get_api_key("openai") == "test-key-not-real-123"
    api_keys.delete_api_key("openai")
    assert api_keys.get_api_key("openai") is None

    with pytest.raises(ValueError):
        api_keys.store_api_key("unknown", "test-key-not-real-123")
