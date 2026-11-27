from __future__ import annotations

import asyncio
import json
from uuid import UUID

from app.ai.errors import AIResponseError
from app.ai.base import ProviderText
from app.ai.gemini_provider import GeminiProvider
from app.ai.orchestrator import AIOrchestrator
from app.services.interrogations import interview
from app.services.interrogations.interview import PreparedInterview


def _json_response(message: str, *, fact_key: str = "F01") -> str:
    return json.dumps(
        {
            "message": message,
            "emotion": "wary",
            "disclosed_fact_keys": [fact_key],
            "maintained_lie_keys": [],
            "admitted_lie_keys": [],
            "referenced_evidence_keys": ["E01"],
        },
        ensure_ascii=False,
    )


class _SequenceProvider(GeminiProvider):
    def __init__(self, outputs: list[str]) -> None:
        super().__init__(api_key="test-only-not-a-real-key", model="test-only")
        self.outputs = iter(outputs)
        self.schemas: list[dict] = []
        self.prompts: list[str] = []

    async def generate_text(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        max_output_tokens: int = 700,
        response_schema: dict | None = None,
    ) -> ProviderText:
        self.prompts.append(user_prompt)
        self.schemas.append(response_schema or {})
        return ProviderText(
            provider="gemini",
            model="test-only",
            text=next(self.outputs),
            input_tokens=12,
            output_tokens=8,
        )


def _prepared() -> PreparedInterview:
    return PreparedInterview(
        case_id=UUID(int=1),
        character_id=UUID(int=2),
        character_kind="witness",
        character_key="anna",
        character_name="Anna Kowalska",
        gender="female",
        case_code="TEST-CASE",
        system_prompt="Odegraj postać.",
        user_prompt='{"allowed_output_keys":{"fact_keys":["F01"]}}',
        grounding_text='{"F01":"Widziała światło w korytarzu","E01":"fotografia"}',
        known_fact_statements={"F01": "Widziała światło w korytarzu."},
        maintainable_lies={},
        confrontable_lies={},
        presented_evidence_id=UUID(int=3),
        proposed_evidence_keys=("E01",),
        proposed_state={"trust": 0.2, "stress": 0.4},
        proposed_contradiction_keys=(),
        existing_interrogation_id=UUID(int=4),
        expected_last_sequence=0,
        api_requests_used=0,
        max_requests_per_interrogation=10,
        session_id=UUID(int=5),
        max_output_tokens=120,
        other_character_names=frozenset(),
    )


def test_response_schema_restricts_claims_to_this_interview_context():
    prepared = _prepared()
    schema = interview._response_schema_for(prepared)

    assert schema["properties"]["disclosed_fact_keys"]["items"]["enum"] == ["F01"]
    assert schema["properties"]["referenced_evidence_keys"]["items"]["enum"] == ["E01"]
    assert "enum" not in interview.INTERVIEW_RESPONSE_SCHEMA["properties"]["disclosed_fact_keys"]["items"]


def test_invalid_claim_is_retried_once_and_retry_tokens_are_counted(monkeypatch):
    prepared = _prepared()
    provider = _SequenceProvider(
        [
            _json_response("Widziałam coś.", fact_key="F999"),
            _json_response("Widziałam światło w korytarzu."),
        ]
    )
    saved: dict[str, object] = {}
    monkeypatch.setattr(interview, "prepare_interview", lambda **_kwargs: prepared)

    def persist(_prepared, _question, _response, result):
        saved["result"] = result
        return "turn saved"

    monkeypatch.setattr(interview, "_persist_turn", persist)

    outcome = asyncio.run(
        interview.ask_character(
            case_id=prepared.case_id,
            character_id=prepared.character_id,
            character_kind="witness",
            question="Co pani widziała?",
            interrogation_id=prepared.existing_interrogation_id,
            orchestrator=AIOrchestrator(provider, fallback_enabled=False, retry_count=0),
        )
    )

    assert outcome == "turn saved"
    assert len(provider.prompts) == 2
    assert "POWTÓRZENIE WALIDACYJNE" in provider.prompts[1]
    assert provider.schemas[0]["properties"]["disclosed_fact_keys"]["items"]["enum"] == ["F01"]
    assert saved["result"].response.input_tokens == 24
    assert saved["result"].response.output_tokens == 16
    assert saved["result"].request_count == 2


def test_second_invalid_claim_is_rejected_without_persisting(monkeypatch):
    prepared = _prepared()
    provider = _SequenceProvider(
        [
            _json_response("Coś widziałam.", fact_key="F999"),
            _json_response("Coś jeszcze widziałam.", fact_key="F998"),
        ]
    )
    persist_calls: list[tuple] = []
    monkeypatch.setattr(interview, "prepare_interview", lambda **_kwargs: prepared)
    monkeypatch.setattr(interview, "_persist_turn", lambda *args: persist_calls.append(args))

    try:
        asyncio.run(
            interview.ask_character(
                case_id=prepared.case_id,
                character_id=prepared.character_id,
                character_kind="witness",
                question="Co pani widziała?",
                interrogation_id=prepared.existing_interrogation_id,
                orchestrator=AIOrchestrator(provider, fallback_enabled=False, retry_count=0),
            )
        )
    except AIResponseError as error:
        assert "spoza wiedzy" in str(error)
    else:
        raise AssertionError("second unsupported answer must be rejected")

    assert len(provider.prompts) == 2
    assert persist_calls == []


def test_grammatical_gender_error_gets_one_correction_before_saving(monkeypatch):
    prepared = _prepared()
    provider = _SequenceProvider(
        [
            _json_response("Widziałem zamkniętą teczkę."),
            _json_response("Widziałam zamkniętą teczkę."),
        ]
    )
    saved: list[tuple] = []
    monkeypatch.setattr(interview, "prepare_interview", lambda **_kwargs: prepared)
    monkeypatch.setattr(interview, "_persist_turn", lambda *args: saved.append(args) or "saved")

    result = asyncio.run(
        interview.ask_character(
            case_id=prepared.case_id,
            character_id=prepared.character_id,
            character_kind="witness",
            question="Co pani widziała?",
            interrogation_id=prepared.existing_interrogation_id,
            orchestrator=AIOrchestrator(provider, fallback_enabled=False, retry_count=0),
        )
    )

    assert result == "saved"
    assert len(provider.prompts) == 2
    assert "rodzaj gramatyczny" in provider.prompts[1]
    assert len(saved) == 1

