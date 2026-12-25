"""Lightweight versioned SQLite migration runner using PRAGMA user_version."""

from __future__ import annotations

from pathlib import Path
import re
import sqlite3
from typing import List, Tuple

MIGRATIONS_DIR = Path(__file__).resolve().parent / "migrations"
_MIGRATION_RE = re.compile(r"^(\d+)_.*\.sql$")


def discover_migrations(migrations_dir: Path = MIGRATIONS_DIR) -> List[Tuple[int, Path]]:
    """Return sorted list of (version, sql_path) pairs."""
    if not migrations_dir.is_dir():
        return []
    found: List[Tuple[int, Path]] = []
    for path in migrations_dir.iterdir():
        if not path.is_file():
            continue
        match = _MIGRATION_RE.match(path.name)
        if match:
            found.append((int(match.group(1)), path))
    found.sort(key=lambda item: item[0])
    return found


def get_schema_version(conn: sqlite3.Connection) -> int:
    """Return current integer PRAGMA user_version."""
    row = conn.execute("PRAGMA user_version;").fetchone()
    return int(row[0]) if row else 0


def apply_migrations(
    conn: sqlite3.Connection,
    migrations_dir: Path = MIGRATIONS_DIR,
) -> int:
    """Apply all pending SQL migrations in version order and return the new version."""
    current = get_schema_version(conn)
    for version, sql_path in discover_migrations(migrations_dir):
        if version <= current:
            continue
        sql = sql_path.read_text(encoding="utf-8")
        # Strip comment-only lines/statements safely via executescript after transaction safety.
        conn.executescript(sql)
        conn.execute(f"PRAGMA user_version = {int(version)};")
        conn.commit()
        current = version
    return current
