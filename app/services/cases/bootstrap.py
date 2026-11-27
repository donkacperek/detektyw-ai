from pathlib import Path

from alembic import command
from alembic.config import Config

from app.services.cases.queries import check_database
from app.services.cases.seed_demo_case import seed_demo_case


def initialize_local_data() -> str:
    """Apply pending migrations and insert the bundled case once off the UI thread."""
    project_root = Path(__file__).resolve().parents[3]
    migration_config = Config(str(project_root / "alembic.ini"))
    migration_config.set_main_option(
        "script_location", str(project_root / "app" / "database" / "migrations")
    )
    command.upgrade(migration_config, "head")
    database_name = check_database()
    seed_demo_case()
    return database_name
