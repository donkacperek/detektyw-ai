"""Restore a PostgreSQL custom-format backup into the local database."""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path
from shutil import which


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("backup", type=Path, help="Ścieżka do pliku kopii .dump")
    parser.add_argument(
        "--yes",
        action="store_true",
        help="Pomiń pytanie potwierdzające; używaj świadomie.",
    )
    args = parser.parse_args()

    backup = args.backup.resolve()
    if not backup.is_file():
        parser.error(f"Nie znaleziono pliku kopii: {backup}")
    if which("docker") is None:
        parser.error("Nie znaleziono polecenia docker w PATH.")

    print("Przywrócenie zastąpi obiekty w lokalnej bazie wskazanej w pliku .env.")
    if not args.yes:
        confirmation = input("Wpisz RESTORE, aby kontynuować: ").strip()
        if confirmation != "RESTORE":
            print("Przerwano; baza nie została zmieniona.")
            return 0

    with backup.open("rb") as backup_file:
        result = subprocess.run(
            [
                "docker", "compose", "exec", "-T", "db", "sh", "-c",
                'pg_restore --exit-on-error --single-transaction --clean --if-exists '
                '--no-owner --username="$POSTGRES_USER" --dbname="$POSTGRES_DB"',
            ],
            cwd=PROJECT_ROOT,
            stdin=backup_file,
            check=False,
        )

    if result.returncode != 0:
        print("Odtwarzanie kopii zakończyło się błędem.", file=sys.stderr)
        return result.returncode

    print("Przywrócono kopię bazy.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
