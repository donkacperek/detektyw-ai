import asyncio
import json
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime

import httpx
import pytest

from app.ai.errors import AIConfigurationError, AIRequestError, AITransientError
from app.ai.gemini_provider import GeminiProvider
from app.ai.openai_provider import OpenAIProvider


def test_openai_responses_api_parsing_and_non_stored_request():
    def handle(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/v1/responses"
        assert request.headers["Authorization"] == "Bearer test-key-not-real"
        body = json.loads(request.content)
        assert body["store"] is False
        assert body["max_output_tokens"] == 123
        assert body["text"]["format"]["type"] == "json_schema"
        assert body["text"]["format"]["strict"] is True
        assert body["text"]["format"]["schema"]["type"] == "object"
        return httpx.Response(
            200,
            json={
                "model": "test-model",
                "output": [
                    {
                        "type": "message",
                        "content": [{"type": "output_text", "text": "Świadek odpowiada."}],
                    }
                ],
                "usage": {"input_tokens": 21, "output_tokens": 8},
            },
        )

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
            provider = OpenAIProvider(api_key="test-key-not-real", model="test-model", client=client)
            return await provider.generate_text(
                system_prompt="Zasady postaci.",
                user_prompt="Pytanie gracza.",
                max_output_tokens=123,
                response_schema={"type": "object", "properties": {"message": {"type": "string"}}},
            )

    result = asyncio.run(run())
    assert result.provider == "openai"
    assert result.text == "Świadek odpowiada."
    assert result.input_tokens == 21
    assert result.output_tokens == 8


def test_gemini_interactions_api_parsing_and_non_stored_request():
    def handle(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/v1beta/interactions"
        assert request.headers["x-goog-api-key"] == "test-key-not-real"
        body = json.loads(request.content)
        assert body["store"] is False
        assert body["system_instruction"] == "Zasady postaci."
        assert body["generation_config"]["max_output_tokens"] == 123
        assert body["response_format"]["mime_type"] == "application/json"
        assert body["response_format"]["schema"]["type"] == "object"
        return httpx.Response(
            200,
            json={
                "model": "test-gemini",
                "steps": [
                    {"type": "model_output", "content": [{"type": "text", "text": "Dobrze."}]}
                ],
                "usage": {"total_input_tokens": 34, "total_output_tokens": 12},
            },
        )

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
            provider = GeminiProvider(api_key="test-key-not-real", model="test-gemini", client=client)
            return await provider.generate_text(
                system_prompt="Zasady postaci.",
                user_prompt="Pytanie gracza.",
                max_output_tokens=123,
                response_schema={"type": "object", "properties": {"message": {"type": "string"}}},
            )

    result = asyncio.run(run())
    assert result.provider == "gemini"
    assert result.text == "Dobrze."
    assert result.input_tokens == 34
    assert result.output_tokens == 12


def test_bad_credentials_are_not_classified_as_transient():
    async def run():
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(
                lambda request: httpx.Response(401, json={"error": {"code": "invalid_api_key"}})
            )
        ) as client:
            provider = OpenAIProvider(api_key="test-key-not-real", model="test-model", client=client)
            return await provider.list_models()

    with pytest.raises(AIConfigurationError, match="HTTP 401"):
        asyncio.run(run())


def test_missing_api_key_is_reported_before_network_request():
    provider = GeminiProvider(model="test-gemini")

    async def run():
        await provider.generate_text(system_prompt="Zasady", user_prompt="Pytanie")

    with pytest.raises(AIConfigurationError, match="Brak klucza API"):
        asyncio.run(run())


def test_rate_limit_is_transient_and_preserves_retry_after():
    async def run():
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(
                lambda request: httpx.Response(
                    429, headers={"Retry-After": "80"}, json={"error": {"code": "rate_limit"}}
                )
            )
        ) as client:
            provider = OpenAIProvider(api_key="test-key-not-real", model="test-model", client=client)
            return await provider.list_models()

    with pytest.raises(AITransientError) as error:
        asyncio.run(run())
    assert error.value.retry_after == 80.0
    assert "kod: rate_limit" in error.value.user_message


def test_retry_after_http_date_is_parsed():
    from app.ai.base import _parse_retry_after

    retry_at = datetime.now(timezone.utc) + timedelta(seconds=20)
    value = _parse_retry_after(format_datetime(retry_at, usegmt=True))

    assert value is not None and 0 < value <= 20


def test_spend_limit_429_is_not_classified_as_temporary_rate_limit():
    async def run():
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(
                lambda request: httpx.Response(
                    429,
                    json={"error": {"code": "project_spend_limit_exceeded"}},
                )
            )
        ) as client:
            provider = OpenAIProvider(api_key="test-key-not-real", model="test-model", client=client)
            return await provider.list_models()

    with pytest.raises(AIRequestError, match="Limit salda lub wydatków"):
        asyncio.run(run())


def test_invalid_model_request_does_not_use_retry_or_fallback():
    from app.ai.orchestrator import AIOrchestrator

    class StubProvider(OpenAIProvider):
        def __init__(self, provider_id: str, error: Exception | None = None) -> None:
            super().__init__(api_key="test-key-not-real", model="stub")
            self.provider_id = provider_id
            self.error = error
            self.calls = 0

        async def generate_text(self, **kwargs):
            self.calls += 1
            if self.error:
                raise self.error
            from app.ai.base import ProviderText

            return ProviderText(self.provider_id, "stub", "ok")

    preferred = StubProvider("openai", AIRequestError("Invalid model"))
    fallback = StubProvider("gemini")
    orchestrator = AIOrchestrator(preferred, fallback, base_retry_delay=0)

    async def run():
        await orchestrator.generate_text(system_prompt="Zasady", user_prompt="Pytanie")

    with pytest.raises(AIRequestError):
        asyncio.run(run())
    assert preferred.calls == 1
    assert fallback.calls == 0
