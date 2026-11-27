from __future__ import annotations

import math
import logging
import re
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any

import httpx

from app.ai.errors import (
    AIConfigurationError,
    AIRequestError,
    AIResponseError,
    AITransientError,
)


logger = logging.getLogger("app.ai")


@dataclass(frozen=True, slots=True)
class ProviderText:
    provider: str
    model: str
    text: str
    input_tokens: int = 0
    output_tokens: int = 0


class AIProvider(ABC):
    provider_id: str

    def __init__(
        self,
        *,
        api_key: str | None = None,
        model: str,
        timeout_seconds: float = 35.0,
        client: httpx.AsyncClient | None = None,
        max_input_characters: int = 24_000,
    ) -> None:
        if not model.strip():
            raise AIConfigurationError("Wybierz model AI w ustawieniach.")
        self._api_key = api_key.strip() if api_key else None
        self.model = model.strip()
        self.timeout = httpx.Timeout(timeout_seconds, connect=8.0)
        self.client = client
        self.max_input_characters = max_input_characters

    def require_api_key(self) -> str:
        if not self._api_key:
            raise AIConfigurationError(
                f"Brak klucza API dla {self.provider_id}. Dodaj go w ustawieniach."
            )
        return self._api_key

    async def request_json(
        self,
        method: str,
        url: str,
        *,
        headers: dict[str, str],
        json_body: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        try:
            if self.client is not None:
                response = await self.client.request(
                    method, url, headers=headers, json=json_body, timeout=self.timeout
                )
            else:
                async with httpx.AsyncClient(timeout=self.timeout) as client:
                    response = await client.request(
                        method, url, headers=headers, json=json_body
                    )
        except (httpx.TimeoutException, httpx.NetworkError) as exc:
            logger.warning(
                "AI provider request failed; provider=%s failure=%s",
                self.provider_id,
                type(exc).__name__,
            )
            raise AITransientError("Dostawca AI jest chwilowo nieosiągalny.") from exc
        except httpx.HTTPError as exc:
            logger.error(
                "AI provider transport failed; provider=%s failure=%s",
                self.provider_id,
                type(exc).__name__,
            )
            raise AIRequestError("Nie udało się wysłać żądania do dostawcy AI.") from exc

        if response.is_error:
            logger.warning(
                "AI provider rejected request; provider=%s status=%s",
                self.provider_id,
                response.status_code,
            )
            self._raise_provider_error(response)
        try:
            payload = response.json()
        except ValueError as exc:
            logger.warning(
                "AI provider returned invalid JSON; provider=%s status=%s",
                self.provider_id,
                response.status_code,
            )
            raise AIResponseError("Dostawca AI zwrócił nieczytelną odpowiedź.") from exc
        if not isinstance(payload, dict):
            raise AIResponseError("Dostawca AI zwrócił nieobsługiwany format odpowiedzi.")
        return payload

    @staticmethod
    def _raise_provider_error(response: httpx.Response) -> None:
        status = response.status_code
        error_code = ""
        error_type = ""
        try:
            body = response.json()
            error = body.get("error", {}) if isinstance(body, dict) else {}
            if isinstance(error, dict):
                error_code = str(error.get("code", "")).casefold()
                error_type = str(error.get("type", error.get("status", ""))).casefold()
        except ValueError:
            pass

        if status in (401, 403):
            if status == 401:
                raise AIConfigurationError("Dostawca odrzucił klucz API (HTTP 401).")
            raise AIConfigurationError("Dostawca odrzucił uprawnienia klucza API (HTTP 403).")
        if status == 429:
            billing_codes = {
                "insufficient_quota",
                "billing_hard_limit_reached",
                "organization_spend_limit_exceeded",
                "project_spend_limit_exceeded",
                "organization_usage_limit_exceeded",
                "credit_balance_exhausted",
            }
            if error_code in billing_codes or error_type == "insufficient_quota":
                raise AIRequestError(
                    "Limit salda lub wydatków API został osiągnięty. "
                    "Sprawdź saldo i limity projektu lub organizacji w panelu dostawcy."
                )

            retry_after = _parse_retry_after(response.headers.get("Retry-After"))
            detail = error_code or error_type
            if not re.fullmatch(r"[a-z][a-z0-9_.-]{0,63}", detail):
                detail = ""
            message = "Dostawca AI ograniczył tempo zapytań"
            if detail:
                message += f" (kod: {detail})"
            message += "."
            if retry_after is not None and retry_after > 0:
                message += f" Spróbuj ponownie po co najmniej {math.ceil(retry_after)} s."
            raise AITransientError(message, retry_after)
        if status == 408 or status >= 500:
            raise AITransientError("Dostawca AI ma chwilowy problem z serwerem.")
        if status == 429 or status in (400, 404, 422):
            raise AIRequestError("Dostawca odrzucił żądanie lub limit rozliczeniowy.")
        raise AIRequestError(f"Dostawca AI zwrócił błąd HTTP {status}.")

    def validate_prompt_size(self, system_prompt: str, user_prompt: str) -> None:
        if not system_prompt.strip() or not user_prompt.strip():
            raise AIRequestError("Zapytanie AI nie może być puste.")
        if len(system_prompt) + len(user_prompt) > self.max_input_characters:
            raise AIRequestError("Kontekst sprawy przekracza bezpieczny limit długości.")

    @abstractmethod
    async def list_models(self) -> list[str]:
        raise NotImplementedError

    @abstractmethod
    async def generate_text(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        max_output_tokens: int = 700,
        response_schema: dict[str, Any] | None = None,
    ) -> ProviderText:
        raise NotImplementedError


def _parse_retry_after(value: str | None) -> float | None:
    if value is None or not value.strip():
        return None
    value = value.strip()
    try:
        seconds = float(value)
    except ValueError:
        try:
            retry_at = parsedate_to_datetime(value)
            if retry_at.tzinfo is None:
                retry_at = retry_at.replace(tzinfo=timezone.utc)
            seconds = (retry_at - datetime.now(timezone.utc)).total_seconds()
        except (TypeError, ValueError, OverflowError):
            return None
    if not math.isfinite(seconds) or seconds < 0:
        return None
    return seconds
