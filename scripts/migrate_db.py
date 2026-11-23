"""Apply numbered SQL migrations as aiops_app, never as the runtime role.

DATABASE_URL_APP=postgresql://aiops_app:... python scripts/migrate_db.py
"""

from __future__ import annotations

import hashlib
import os
import sys
import time
from pathlib import Path

import psycopg
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
MIGRATION_LOCK = 31300


def connect(url: str):
    # Newly scheduled k3s pods can precede NetworkPolicy IP propagation.
    for attempt in range(10):
        try:
            return psycopg.connect(url, connect_timeout=3)
        except psycopg.OperationalError:
            if attempt == 9:
                raise
            time.sleep(2)


def migrate(url: str, directory: Path = ROOT / "db" / "migrations") -> list[str]:
    applied = []
    with connect(url) as conn:
        conn.execute("SELECT pg_advisory_xact_lock(%s)", (MIGRATION_LOCK,))
        if conn.execute("SELECT current_user").fetchone()[0] != "aiops_app":
            raise ValueError("Migration requires aiops_app (DATABASE_URL_APP)")
        conn.execute(
            "CREATE TABLE IF NOT EXISTS schema_migrations "
            "(name text PRIMARY KEY, sha256 text NOT NULL, applied_at timestamptz NOT NULL DEFAULT now())"
        )
        conn.execute("REVOKE ALL ON schema_migrations FROM aiops_runtime")
        for path in sorted(directory.glob("[0-9]*.sql")):
            body = path.read_text(encoding="utf-8")
            checksum = hashlib.sha256(body.encode()).hexdigest()
            previous = conn.execute("SELECT sha256 FROM schema_migrations WHERE name = %s", (path.name,)).fetchone()
            if previous:
                if previous[0] != checksum:
                    raise ValueError(f"Applied migration changed: {path.name}")
                continue
            conn.execute(body, prepare=False)
            conn.execute("INSERT INTO schema_migrations (name, sha256) VALUES (%s, %s)", (path.name, checksum))
            applied.append(path.name)
    return applied


def main() -> int:
    load_dotenv(ROOT / ".env")
    url = os.environ.get("DATABASE_URL_APP", "")
    if not url:
        print("Set DATABASE_URL_APP to the aiops_app connection URL", file=sys.stderr)
        return 2
    try:
        applied = migrate(url)
    except Exception as exc:
        # Never print a connection URL/password in logs.
        print(f"Migration failed ({type(exc).__name__})", file=sys.stderr)
        return 1
    print("Applied: " + (", ".join(applied) or "already up to date"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
