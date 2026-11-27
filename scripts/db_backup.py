"""Create a custom-format PostgreSQL backup using the local Compose service."""

from __future__ import annotations

import argparse
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from shutil import which


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        type=Path,
        help="Ścieżka do pliku kopii (domyślnie: backups/ai-detektyw-<data>.dump)",
    )
    args = parser.parse_args()

    if which("docker") is None:
        parser.error("Nie znaleziono polecenia docker w PATH.")

    output = args.output or (
        PROJECT_ROOT / "backups" / f"ai-detektyw-{datetime.now().strftime('%Y%m%d-%H%M%S')}.dump"
    )
    if not output.is_absolute():
        output = PROJECT_ROOT / output
    output.parent.mkdir(parents=True, exist_ok=True)

    created = False
    try:
        with output.open("xb") as backup_file:
            created = True
            result = subprocess.run(
                [
                    "docker", "compose", "exec", "-T", "db", "sh", "-c",
                    'pg_dump --format=custom --no-owner --username="$POSTGRES_USER" '
                    '--dbname="$POSTGRES_DB"',
                ],
                cwd=PROJECT_ROOT,
                stdout=backup_file,
                stderr=subprocess.PIPE,
                check=False,
            )
    except FileExistsError:
        print(f"Plik już istnieje; nie nadpisano: {output}", file=sys.stderr)
        return 2
    except OSError as exc:
        if created:
            output.unlink(missing_ok=True)
        print(f"Nie udało się utworzyć kopii: {exc}", file=sys.stderr)
        return 1

    if result.returncode != 0:
        output.unlink(missing_ok=True)
        message = result.stderr.decode(errors="replace").strip()
        print(message or "pg_dump zakończył się błędem.", file=sys.stderr)
        return result.returncode

    if output.stat().st_size == 0:
        output.unlink(missing_ok=True)
        print("pg_dump zwrócił pustą kopię.", file=sys.stderr)
        return 1

    print(f"Zapisano kopię bazy: {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
