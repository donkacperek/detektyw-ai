import json

import pytest

from app.ai.errors import AIResponseError
from app.services.cases.scenario_schema import CharacterSpec
from app.services.interrogations.interview import (
    INTERVIEW_RESPONSE_SCHEMA,
    InterviewResponse,
    parse_interview_response,
    render_character_reply,
)
from app.services.interrogations.personality import grammar_guidance, profile_for_prompt


def _persona(
    key: str,
    name: str,
    gender: str,
    traits: list[str],
    speech: str,
    *,
    attitude: str = "neutral",
) -> CharacterSpec:
    return CharacterSpec(
        key=key,
        kind="witness",
        full_name=name,
        gender=gender,
        age=34,
        occupation="świadek",
        biography=f"Historia {name}.",
        personality={"traits": traits, "stress_signs": ["milknie"]},
        speech_style=speech,
        motivations=["ochrona bliskiej osoby"],
        secrets=["nie powiedziała całej prawdy"],
        stress_level=0.3,
        credibility=0.7,
        attitude=attitude,
        relationships={},
    )


PERSONAS = (
    _persona("anna", "Anna Kowalska", "female", ["spokojna", "opanowana"], "Mówi formalnie i waży słowa."),
    _persona("ewa", "Ewa Nowak", "female", ["nerwowa", "nieufna"], "Mówi szybko i często się poprawia."),
    _persona("marek", "Marek Wiśniewski", "male", ["arogancki", "pewny siebie"], "Odpowiada krótko i dominująco."),
    _persona("jan", "Jan Zieliński", "male", ["małomówny", "zamknięty"], "Unika rozwiniętych odpowiedzi."),
    _persona("alex", "Alex Nowak", "nonbinary", ["życzliwa", "ostrożna"], "Mówi ciepło, ale nie ujawnia sekretu."),
)


def _response(**overrides: object) -> str:
    data: dict[str, object] = {
        "message": "Nie mam pewności. Pamiętam tylko to, co sama widziałam.",
        "emotion": "wary",
        "disclosed_fact_keys": [],
        "maintained_lie_keys": [],
        "admitted_lie_keys": [],
        "referenced_evidence_keys": [],
    }
    data.update(overrides)
    return json.dumps(data, ensure_ascii=False)


def test_model_dialogue_is_returned_verbatim_instead_of_a_template():
    response = InterviewResponse.model_validate_json(
        _response(message="Nie pamiętam dokładnie, co wtedy zrobiłam.")
    )

    assert render_character_reply(None, response) == "Nie pamiętam dokładnie, co wtedy zrobiłam."


def test_response_accepts_only_claim_keys_from_this_character_and_context():
    response = parse_interview_response(
        _response(
            disclosed_fact_keys=["F01"],
            referenced_evidence_keys=["E01"],
        ),
        allowed_fact_keys={"F01"},
        allowed_lie_keys={"L01"},
        admitted_lie_keys=set(),
        allowed_evidence_keys={"E01"},
        grounding_text='{"F01":"widziała wejście","E01":"fotografia"}',
    )

    assert response.disclosed_fact_keys == ["F01"]
    assert response.referenced_evidence_keys == ["E01"]
    assert response.message.startswith("Nie mam pewności")


def test_response_rejects_unknown_facts_lies_evidence_and_unbacked_times():
    common = {
        "allowed_fact_keys": {"F01"},
        "allowed_lie_keys": {"L01"},
        "admitted_lie_keys": set(),
        "allowed_evidence_keys": {"E01"},
        "grounding_text": "Wiadomo, że drzwi były otwarte.",
    }
    with pytest.raises(AIResponseError, match="spoza wiedzy"):
        parse_interview_response(_response(disclosed_fact_keys=["F99"]), **common)
    with pytest.raises(AIResponseError, match="czas lub liczbę"):
        parse_interview_response(
            _response(message="Byłam tam o 23:41."), **common
        )
    with pytest.raises(AIResponseError, match="osoby spoza kontekstu"):
        parse_interview_response(
            _response(message="Marek też tam był."),
            **{**common, "other_character_names": {"Marek Wiśniewski"}},
        )


def test_malformed_json_and_out_of_role_model_text_are_never_saved_as_dialogue():
    common = {
        "allowed_fact_keys": set(),
        "allowed_lie_keys": set(),
        "admitted_lie_keys": set(),
        "allowed_evidence_keys": set(),
        "grounding_text": "{}",
    }
    with pytest.raises(AIResponseError, match="formacie"):
        parse_interview_response("Nie wiem", **common)
    with pytest.raises(AIResponseError, match="wyszła z roli"):
        parse_interview_response(
            _response(message="Jako sztuczna inteligencja nie mogę tego wiedzieć."), **common
        )


@pytest.mark.parametrize(
    ("expected_gender", "message"),
    [
        ("female", "Widziałem zamkniętą teczkę."),
        ("male", "Widziałam zamkniętą teczkę."),
        ("nonbinary", "Widziałam zamkniętą teczkę."),
        ("nonbinary", "Widziałem zamkniętą teczkę."),
    ],
)
def test_response_rejects_inconsistent_first_person_past_gender(expected_gender, message):
    with pytest.raises(AIResponseError, match="rodzaj gramatyczny"):
        parse_interview_response(
            _response(message=message),
            allowed_fact_keys=set(),
            allowed_lie_keys=set(),
            admitted_lie_keys=set(),
            allowed_evidence_keys=set(),
            grounding_text="{}",
            expected_gender=expected_gender,
        )


def test_response_accepts_matching_first_person_gender_and_neutral_nonbinary_forms():
    female = parse_interview_response(
        _response(message="Widziałam zamkniętą teczkę."),
        allowed_fact_keys=set(),
        allowed_lie_keys=set(),
        admitted_lie_keys=set(),
        allowed_evidence_keys=set(),
        grounding_text="{}",
        expected_gender="female",
    )
    male = parse_interview_response(
        _response(message="Widziałem zamkniętą teczkę."),
        allowed_fact_keys=set(),
        allowed_lie_keys=set(),
        admitted_lie_keys=set(),
        allowed_evidence_keys=set(),
        grounding_text="{}",
        expected_gender="male",
    )
    neutral = parse_interview_response(
        _response(message="Pamiętam, że na biurku stała zamknięta teczka."),
        allowed_fact_keys=set(),
        allowed_lie_keys=set(),
        admitted_lie_keys=set(),
        allowed_evidence_keys=set(),
        grounding_text="{}",
        expected_gender="nonbinary",
    )

    assert female.message.startswith("Widziałam")
    assert male.message.startswith("Widziałem")
    assert neutral.message.startswith("Pamiętam")


def test_five_personalities_have_distinct_voice_and_explicit_polish_gender_guidance():
    profiles = [profile_for_prompt(item) for item in PERSONAS]
    voices = [profile["speech_style"] for profile in profiles]

    assert len(set(voices)) == 5
    assert profiles[0]["gender"] == "female"
    assert profiles[2]["gender"] == "male"
    assert profiles[4]["gender"] == "nonbinary"
    assert "byłam" in grammar_guidance("female")
    assert "byłem" in grammar_guidance("male")
    assert "przebuduj zdanie" in grammar_guidance("nonbinary")


def test_old_scenarios_infer_gender_from_polish_first_name():
    nina = _persona("nina", "Nina Sowa", "unspecified", ["serdeczna"], "Mówi obrazowo.")
    marek = _persona("marek", "Marek Wrona", "unspecified", ["opanowany"], "Mówi technicznie.")

    assert profile_for_prompt(nina)["gender"] == "female"
    assert profile_for_prompt(marek)["gender"] == "male"


def test_structured_output_schema_requires_real_dialogue_and_provenance_fields():
    assert set(INTERVIEW_RESPONSE_SCHEMA["required"]) == set(
        INTERVIEW_RESPONSE_SCHEMA["properties"]
    )
    assert INTERVIEW_RESPONSE_SCHEMA["additionalProperties"] is False
    assert INTERVIEW_RESPONSE_SCHEMA["properties"]["message"]["type"] == "string"
