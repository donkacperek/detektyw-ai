from __future__ import annotations

import re
from typing import Any


def initial_state(attitude: str, stress: float, previous: object = None) -> dict[str, float]:
    if isinstance(previous, dict):
        try:
            return {
                "trust": _clamp(float(previous.get("trust", 0.4))),
                "stress": _clamp(float(previous.get("stress", stress))),
                "cooperation": _clamp(float(previous.get("cooperation", 0.4))),
                "frustration": _clamp(float(previous.get("frustration", 0.0))),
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
    }


def advance_state(
    current: dict[str, float],
    *,
    question: str,
    evidence_strength: float = 0.0,
    verified_contradiction: bool = False,
    repeated_question: bool = False,
) -> dict[str, float]:
    """Deterministic, case-independent turn rules. No random emotion shifts."""
    text = question.casefold()
    polite = any(
        phrase in text
        for phrase in ("proszę", "dziękuję", "dobry wieczór", "czy może", "rozumiem")
    )
    accusatory = any(
        phrase in text
        for phrase in ("kłam", "nie wierzę", "oskarż", "przyłapa", "wiem, że", "wiem że")
    )
    values = dict(current)
    if polite:
        values["trust"] += 0.035
        values["cooperation"] += 0.025
        values["stress"] -= 0.025
    if accusatory:
        values["trust"] -= 0.055
        values["cooperation"] -= 0.04
        values["stress"] += 0.07
        values["frustration"] += 0.035
    if evidence_strength > 0:
        weight = min(1.0, max(0.0, evidence_strength))
        values["stress"] += 0.035 + 0.08 * weight
        if verified_contradiction:
            values["frustration"] += 0.025
    if repeated_question:
        values["frustration"] += 0.06
        values["cooperation"] -= 0.02
    return {key: _clamp(value) for key, value in values.items()}


def state_label(state: dict[str, float]) -> str:
    if state.get("frustration", 0) >= 0.65:
        return "traci cierpliwość"
    if state.get("stress", 0) >= 0.75:
        return "jest pod silną presją"
    if state.get("cooperation", 0) >= 0.65:
        return "chętniej współpracuje"
    if state.get("trust", 0) <= 0.25:
        return "zachowuje duży dystans"
    return "zachowuje ostrożność"


def normalized_question(value: str) -> str:
    return re.sub(r"\W+", " ", value.casefold(), flags=re.UNICODE).strip()


def _clamp(value: float) -> float:
    return min(1.0, max(0.0, value))
