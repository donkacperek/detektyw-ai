import asyncio

import pytest

from app.ai.base import AIProvider, ProviderText
from app.ai.errors import AITransientError
from app.ai.orchestrator import AIOrchestrator
from app.ai.simulated_provider import SimulatedProvider


class StubProvider(AIProvider):
    def __init__(self, provider_id: str, outcomes: list[object]) -> None:
        super().__init__(model="stub-model")
        self.provider_id = provider_id
        self.outcomes = outcomes
        self.calls = 0

    async def list_models(self) -> list[str]:
        return [self.model]

    async def generate_text(self, **kwargs) -> ProviderText:
        self.calls += 1
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return ProviderText(self.provider_id, self.model, str(outcome))


def test_transient_outage_retries_then_falls_back_with_visible_notice():
    preferred = StubProvider("openai", [AITransientError("timeout"), AITransientError("timeout")])
    fallback = StubProvider("gemini", ["Odpowiedź alternatywnego dostawcy"])
    orchestrator = AIOrchestrator(
        preferred,
        fallback,
        retry_count=1,
        base_retry_delay=0,
    )

    result = asyncio.run(orchestrator.generate_text(system_prompt="Zasady", user_prompt="Pytanie"))

    assert result.used_fallback is True
    assert result.response.provider == "gemini"
    assert result.notice is not None and "użyto dostawcy gemini" in result.notice
    assert preferred.calls == 2
    assert fallback.calls == 1


def test_fallback_can_be_disabled():
    preferred = StubProvider("openai", [AITransientError("timeout")])
    fallback = StubProvider("gemini", ["nie powinno się pojawić"])
    orchestrator = AIOrchestrator(
        preferred,
        fallback,
        fallback_enabled=False,
        retry_count=0,
        base_retry_delay=0,
    )

    async def run():
        await orchestrator.generate_text(system_prompt="Zasady", user_prompt="Pytanie")

    with pytest.raises(AITransientError):
        asyncio.run(run())
    assert fallback.calls == 0


def test_long_retry_after_is_reported_without_retrying_early():
    preferred = StubProvider("openai", [AITransientError("limit reached", retry_after=75)])
    orchestrator = AIOrchestrator(
        preferred,
        retry_count=1,
        base_retry_delay=0,
    )

    async def run():
        await orchestrator.generate_text(system_prompt="Zasady", user_prompt="Pytanie")

    with pytest.raises(AITransientError) as error:
        asyncio.run(run())

    assert preferred.calls == 1
    assert error.value.retry_after == 75
    assert "75 s" in error.value.user_message


def test_simulated_provider_works_without_internet_or_api_key():
    result = asyncio.run(
        SimulatedProvider().generate_text(system_prompt="Zasady", user_prompt="Pytanie")
    )

    assert result.provider == "simulated"
    assert "TRYB TESTOWY" in result.text


def test_request_budget_caps_preferred_and_fallback_provider_attempts():
    preferred = StubProvider("openai", [AITransientError("timeout")])
    fallback = StubProvider("gemini", ["odpowiedź"])
    orchestrator = AIOrchestrator(
        preferred,
        fallback,
        retry_count=0,
        base_retry_delay=0,
    )

    result = asyncio.run(
        orchestrator.generate_text(
            system_prompt="Zasady",
            user_prompt="Pytanie",
            max_requests=2,
        )
    )

    assert preferred.calls == 1
    assert fallback.calls == 1
    assert result.request_count == 2


def test_request_budget_one_does_not_retry_or_call_fallback():
    preferred = StubProvider("openai", [AITransientError("timeout")])
    fallback = StubProvider("gemini", ["nie powinno się pojawić"])
    orchestrator = AIOrchestrator(
        preferred,
        fallback,
        retry_count=1,
        base_retry_delay=0,
    )

    with pytest.raises(AITransientError) as error:
        asyncio.run(
            orchestrator.generate_text(
                system_prompt="Zasady",
                user_prompt="Pytanie",
                max_requests=1,
            )
        )

    assert preferred.calls == 1
    assert fallback.calls == 0
    assert error.value.request_count == 1
