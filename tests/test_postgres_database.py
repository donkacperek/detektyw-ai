from sqlalchemy import inspect, text
from sqlalchemy.orm import Session

from app.config.settings import get_settings
from app.database.base import Base
from app.database.models import CaseRecord, CaseScenario  # noqa: F401
from app.database import models  # noqa: F401 - register all mapped tables
from sqlalchemy import create_engine
from sqlalchemy.exc import DBAPIError
import pytest


def test_database_accepts_connections():
    engine = create_engine(get_settings().database_url, pool_pre_ping=True)
    try:
        with engine.connect() as connection:
            assert connection.scalar(text("SELECT 1")) == 1
    finally:
        engine.dispose()


def test_migration_has_created_required_tables():
    engine = create_engine(get_settings().database_url, pool_pre_ping=True)
    try:
        table_names = set(inspect(engine).get_table_names())
        assert "alembic_version" in table_names
        assert set(Base.metadata.tables) <= table_names
    finally:
        engine.dispose()


def test_locked_canonical_scenario_cannot_be_changed_or_deleted():
    engine = create_engine(get_settings().database_url, pool_pre_ping=True)
    try:
        with Session(engine) as session:
            case = CaseRecord(
                case_code="TEST-IMMUTABLE-001",
                title="Test case",
                synopsis="Temporary test record.",
                difficulty=1,
                status="available",
                metadata_json={},
            )
            session.add(case)
            session.flush()
            scenario = CaseScenario(
                case_id=case.id,
                canonical_truth={"culprit": "canonical"},
                solution_criteria={"culprit": "canonical"},
                is_locked=True,
            )
            session.add(scenario)
            session.flush()

            with pytest.raises(DBAPIError):
                with session.begin_nested():
                    scenario.canonical_truth = {"culprit": "changed"}
                    session.flush()

            with pytest.raises(DBAPIError):
                with session.begin_nested():
                    session.delete(scenario)
                    session.flush()

            session.rollback()
    finally:
        engine.dispose()
