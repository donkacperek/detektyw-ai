from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.sql.sqltypes import Uuid

from app.database.base import Base
from app.database import models  # noqa: F401 - import all mapped classes


EXPECTED_TABLES = {
    "detective_profiles",
    "cases",
    "case_scenarios",
    "suspects",
    "witnesses",
    "witness_knowledge",
    "interrogations",
    "messages",
    "evidence",
    "evidence_connections",
    "locations",
    "timeline_events",
    "investigation_sessions",
    "detective_notes",
    "hypotheses",
    "case_solutions",
    "achievements",
    "user_achievements",
    "settings",
}


def test_required_tables_are_registered():
    assert EXPECTED_TABLES <= set(Base.metadata.tables)


def test_every_table_uses_uuid_primary_key():
    for table in Base.metadata.tables.values():
        primary_key_columns = list(table.primary_key.columns)
        assert len(primary_key_columns) == 1, table.name
        assert isinstance(primary_key_columns[0].type, Uuid), table.name


def test_scenario_truth_is_structured_json():
    truth = Base.metadata.tables["case_scenarios"].c.canonical_truth
    assert isinstance(truth.type, JSONB)
    assert not truth.nullable
