from keyring import delete_password, get_password, set_password

SERVICE_NAME = "AI-DETEKTYW"
ALLOWED_PROVIDERS = {"openai", "gemini"}


def store_api_key(provider: str, value: str) -> None:
    provider = _validate_provider(provider)
    key = value.strip()
    if len(key) < 12 or len(key) > 512:
        raise ValueError("Klucz API ma nieprawidłową długość.")
    set_password(SERVICE_NAME, provider, key)


def get_api_key(provider: str) -> str | None:
    return get_password(SERVICE_NAME, _validate_provider(provider))


def delete_api_key(provider: str) -> None:
    provider = _validate_provider(provider)
    if get_password(SERVICE_NAME, provider) is None:
        return
    delete_password(SERVICE_NAME, provider)


def _validate_provider(provider: str) -> str:
    normalized = provider.strip().casefold()
    if normalized not in ALLOWED_PROVIDERS:
        raise ValueError("Nieobsługiwany dostawca API.")
    return normalized
