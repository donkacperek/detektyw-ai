from __future__ import annotations

import json
from pathlib import Path
from uuid import UUID

from sqlalchemy import select

from app.database.models import CaseRecord, CaseScenario, Evidence, Location, Suspect, Witness, WitnessKnowledge
from app.database.session import SessionLocal
from app.services.cases.scenario_schema import CaseScenarioPackage


DEFAULT_SCENARIO_PATH = Path(__file__).resolve().parents[3] / "data" / "cases" / "cisza_przed_polnoca.json"


def load_demo_scenario(path: Path = DEFAULT_SCENARIO_PATH) -> CaseScenarioPackage:
    payload = json.loads(path.read_text(encoding="utf-8"))
    return CaseScenarioPackage.model_validate(payload)


def seed_demo_case(path: Path = DEFAULT_SCENARIO_PATH) -> UUID:
    """Insert the bundled case once; never replace a saved or canonical case."""
    scenario = load_demo_scenario(path)
    with SessionLocal.begin() as session:
        existing = session.scalar(
            select(CaseRecord).where(CaseRecord.case_code == scenario.case.case_code)
        )
        if existing is not None:
            locked_scenario = session.scalar(
                select(CaseScenario).where(CaseScenario.case_id == existing.id)
            )
            if locked_scenario is None or not locked_scenario.is_locked:
                raise RuntimeError(
                    f"Case {existing.case_code} already exists without a locked canonical scenario; refusing to overwrite it."
                )
            return existing.id

        case = CaseRecord(
            case_code=scenario.case.case_code,
            title=scenario.case.title,
            synopsis=scenario.case.synopsis,
            difficulty=scenario.case.difficulty,
            status="available",
            estimated_minutes=scenario.case.estimated_minutes,
            metadata_json={"scenario_schema_version": scenario.schema_version, "bundled": True},
        )
        session.add(case)
        session.flush()

        locations: dict[str, Location] = {}
        for item in scenario.locations:
            location = Location(
                case_id=case.id,
                name=item.name,
                description=item.description,
                map_data={"key": item.key},
            )
            session.add(location)
            locations[item.key] = location
        session.flush()

        people: dict[str, Suspect | Witness] = {}
        for item in scenario.characters:
            common = {
                "case_id": case.id,
                "full_name": item.full_name,
                "age": item.age,
                "occupation": item.occupation,
                "biography": item.biography,
                "personality": item.personality,
                "speech_style": item.speech_style,
                "motivations": item.motivations,
                # Secret details live only in the locked scenario, not on the normal character record.
                "secrets": [],
                "stress_level": item.stress_level,
                "credibility": item.credibility,
                "attitude": item.attitude,
                "relationship_data": item.relationships,
            }
            person: Suspect | Witness
            if item.kind == "suspect":
                person = Suspect(**common)
            else:
                person = Witness(**common)
            session.add(person)
            people[item.key] = person
        session.flush()

        for character_key, person in people.items():
            if isinstance(person, Witness):
                knowledge = scenario.character_knowledge[character_key]
                session.add(
                    WitnessKnowledge(
                        witness_id=person.id,
                        known_fact_keys=knowledge.known_fact_keys,
                        unknown_fact_keys=knowledge.unknown_fact_keys,
                        secrets_known=knowledge.secret_keys,
                        lies=knowledge.lie_keys,
                        knowledge_rules={
                            "canonical_scope": "locked_scenario",
                            "never_infer_unknown_facts": True,
                        },
                    )
                )

        for item in scenario.evidence:
            session.add(
                Evidence(
                    case_id=case.id,
                    location_id=locations[item.location_key].id,
                    evidence_code=item.key,
                    name=item.name,
                    description=item.description,
                    category=item.category,
                    found_at=item.found_at,
                    related_people=item.related_character_keys,
                    related_events=item.related_event_keys,
                    # Keep conclusions out of the evidence list until the analysis flow exposes them.
                    significance={},
                    importance=item.importance,
                    source=item.source,
                    analysis_status=item.analysis_status,
                    detective_notes="",
                )
            )

        session.add(
            CaseScenario(
                case_id=case.id,
                version=scenario.schema_version,
                canonical_truth=scenario.model_dump(mode="json"),
                solution_criteria=scenario.solution_criteria.model_dump(mode="json"),
                is_locked=True,
            )
        )
        session.flush()
        return case.id
