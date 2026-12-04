"""Deterministic emotional state of a questioned character.

Besides trust, stress, cooperation and frustration every character has
``composure`` (opanowanie): how well they still hold their story together.
Hard, pointed questions, evidence that concerns them and exposed contradictions
wear it down. As it falls the character passes through four stages, and each
stage unlocks more of the truth (see ``app.services.interrogations.interview``):

==========  ==============  ==============================================
Stage       Composure       What the character does
==========  ==============  ==============================================
calm        >= 0.60         Sticks to the story; admits a lie only when
                            the evidence fully contradicts it.
nervous     0.35 – 0.60     Gets tangled; one matching piece of evidence
                            is enough to make them admit a lie.
cracking    0.12 – 0.35     May drop any lie and starts to let slip what
                            they know about the culprit.
broken      < 0.12          Gives up: admits every lie and says plainly
                            what they know about the culprit.
==========  ==============  ==============================================
"""

from __future__ import annotations

import re
from typing import Literal


CrackStage = Literal["calm", "nervous", "cracking", "broken"]

STAGE_ORDER: tuple[CrackStage, ...] = ("calm", "nervous", "cracking", "broken")
STAGE_LABELS: dict[CrackStage, str] = {
    "calm": "Opanowany",
    "nervous": "Nerwowy",
    "cracking": "Zaczyna pękać",
    "broken": "Złamany",
}
STAGE_PROTOCOL_NOTES: dict[CrackStage, str] = {
    "nervous": "Przesłuchiwany wyraźnie się denerwuje i zaczyna plątać w zeznaniach.",
    "cracking": "Przesłuchiwany zaczyna pękać. Jego wersja przestaje się trzymać.",
    "broken": "Przesłuchiwany załamał się. Jest gotów powiedzieć wszystko, co wie.",
}

_ACCUSATORY = (
    "kłam", "nie wierzę", "oskarż", "przyłapa", "wiem, że", "wiem że", "ukrywa",
    "przyznaj", "nie ściemniaj", "dość", "zrobił pan", "zrobiła pani", "zrobiłeś",
    "zrobiłaś", "ukradł", "winny", "winna", "areszt", "zatrzyma",
)
_PROBING = (
    "dlaczego", "po co", "gdzie pan był", "gdzie pani była", "gdzie był", "gdzie była",
    "co pan robił", "co pani robiła", "co robił", "co robiła", "alibi", "klucz",
    "tłumacz", "wyjaśn", "sprzeczn", "nie zgadza", "dowód", "nagrani", "zapis",
    "rejestr", "kto ", "motyw", "pieniądz", "dług", "prawd", "o której", "naprawdę",
    "widział", "słyszał", "sam ", "sama ",
)
_POLITE = ("proszę", "dziękuję", "dobry wieczór", "czy może", "rozumiem", "spokojnie")

_RESILIENCE = {
    "cooperative": 1.35,
    "polite": 1.2,
    "neutral": 1.0,
    "formal": 0.95,
    "evasive": 0.9,
    "defensive": 0.85,
    "hostile": 0.8,
}


def initial_state(attitude: str, stress: float, previous: object = None) -> dict[str, float]:
    if isinstance(previous, dict):
        try:
            return {
                "trust": _clamp(float(previous.get("trust", 0.4))),
                "stress": _clamp(float(previous.get("stress", stress))),
                "cooperation": _clamp(float(previous.get("cooperation", 0.4))),
                "frustration": _clamp(float(previous.get("frustration", 0.0))),
                "composure": _clamp(
                    float(previous.get("composure", _starting_composure(stress)))
                ),
            }
        except (TypeError, ValueError):
            pass
    baseline = {
        "cooperative": 0.68,
        "polite": 0.52,
        "formal": 0.43,
        "defensive": 0.32,
        "evasive": 0.28,
        "hostile": 0.18,
        "neutral": 0.42,
    }.get(attitude.casefold(), 0.4)
    return {
        "trust": baseline,
        "stress": _clamp(stress),
        "cooperation": baseline,
        "frustration": 0.0,
        "composure": _starting_composure(stress),
    }


def question_pressure(question: str) -> float:
    """How hard a question presses, from 0 (small talk) to 1 (direct accusation)."""
    text = question.casefold()
    accusations = sum(1 for phrase in _ACCUSATORY if phrase in text)
    probes = sum(1 for phrase in _PROBING if phrase in text)
    return min(1.0, 0.5 * accusations + 0.25 * probes)


def advance_state(
    current: dict[str, float],
    *,
    question: str,
    evidence_strength: float = 0.0,
    verified_contradiction: bool = False,
    repeated_question: bool = False,
    evidence_concerns_character: bool = False,
    new_contradiction: bool = False,
    attitude: str = "neutral",
) -> dict[str, float]:
    """Deterministic, case-independent turn rules. No random emotion shifts."""
    text = question.casefold()
    polite = any(phrase in text for phrase in _POLITE)
    pressure = question_pressure(question)
    accusatory = any(phrase in text for phrase in _ACCUSATORY)
    values = dict(current)
    values.setdefault("composure", _starting_composure(values.get("stress", 0.3)))
    if polite:
        values["trust"] += 0.035
        values["cooperation"] += 0.025
        values["stress"] -= 0.025
    if accusatory:
        values["trust"] -= 0.055
        values["cooperation"] -= 0.04
        values["stress"] += 0.07
        values["frustration"] += 0.035

    # Composure only falls under real pressure; a repeated question changes
    # nothing but the character's patience, so spamming the same line is useless.
    erosion = 0.0
    if not repeated_question:
        erosion += 0.11 * pressure
    if evidence_strength > 0:
        weight = min(1.0, max(0.0, evidence_strength))
        values["stress"] += 0.035 + 0.08 * weight
        erosion += 0.04 + 0.08 * weight
        if evidence_concerns_character:
            erosion += 0.07
        if verified_contradiction:
            values["frustration"] += 0.025
    if new_contradiction:
        erosion += 0.12
    if polite and pressure == 0:
        erosion -= 0.02
    values["composure"] -= erosion * _RESILIENCE.get(attitude.casefold(), 1.0)
    values["stress"] += 0.4 * max(0.0, erosion)

    if repeated_question:
        values["frustration"] += 0.06
        values["cooperation"] -= 0.02
    return {key: _clamp(value) for key, value in values.items()}


def crack_stage(state: dict[str, float]) -> CrackStage:
    composure = state.get("composure", 1.0)
    if composure < 0.12:
        return "broken"
    if composure < 0.35:
        return "cracking"
    if composure < 0.60:
        return "nervous"
    return "calm"


def state_label(state: dict[str, float]) -> str:
    stage = crack_stage(state)
    if stage == "broken":
        return "załamał się i mówi prawdę"
    if stage == "cracking":
        return "zaczyna pękać"
    if state.get("frustration", 0) >= 0.65:
        return "traci cierpliwość"
    if stage == "nervous" or state.get("stress", 0) >= 0.75:
        return "jest pod silną presją"
    if state.get("cooperation", 0) >= 0.65:
        return "chętniej współpracuje"
    if state.get("trust", 0) <= 0.25:
        return "zachowuje duży dystans"
    return "zachowuje ostrożność"


def normalized_question(value: str) -> str:
    return re.sub(r"\W+", " ", value.casefold(), flags=re.UNICODE).strip()


def _starting_composure(stress: float) -> float:
    return _clamp(1.0 - 0.45 * _clamp(stress))


def _clamp(value: float) -> float:
    return min(1.0, max(0.0, value))
