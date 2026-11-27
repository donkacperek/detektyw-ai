import json

import pytest
from pydantic import ValidationError

from app.services.cases.seed_demo_case import DEFAULT_SCENARIO_PATH, load_demo_scenario
from app.services.cases.scenario_schema import CaseScenarioPackage


def test_bundled_case_has_complete_validated_deduction_data():
    scenario = load_demo_scenario()

    assert scenario.case.case_code == "AID-001"
    assert len(scenario.characters) == 5
    assert len(scenario.evidence) >= 10
    assert len(scenario.locations) >= 3
    assert scenario.truth.culprit_key in {item.key for item in scenario.characters}
    assert sum(scenario.solution_criteria.weights.model_dump().values()) == 100


def test_scenario_rejects_dangling_evidence_event_reference():
    payload = json.loads(DEFAULT_SCENARIO_PATH.read_text(encoding="utf-8"))
    payload["evidence"][0]["related_event_keys"] = ["event_that_does_not_exist"]

    with pytest.raises(ValidationError, match="unknown event"):
        CaseScenarioPackage.model_validate(payload)
