"""Lightweight versioned SQLite migration runner using PRAGMA user_version."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
import re
import shutil
import sqlite3
from typing import List, Optional, Tuple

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


def _backup_database_if_file(conn: sqlite3.Connection, current_version: int = 0) -> Optional[Path]:
    """Create a pre-migration timestamped + latest .bak copy for file-backed SQLite databases."""
    try:
        rows = conn.execute("PRAGMA database_list;").fetchall()
        for row in rows:
            if row[1] == "main" and row[2]:
                db_file = Path(row[2])
                if db_file.is_file():
                    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
                    versioned_bak = db_file.with_name(f"{db_file.name}.bak.v{int(current_version)}.{stamp}")
                    shutil.copy2(db_file, versioned_bak)
                    shutil.copy2(db_file, db_file.with_suffix(db_file.suffix + ".bak"))
                    return versioned_bak
                break
    except Exception:
        pass
    return None


def apply_migrations(
    conn: sqlite3.Connection,
    migrations_dir: Path = MIGRATIONS_DIR,
) -> int:
    """Apply all pending SQL migrations in version order and return the new version."""
    current = get_schema_version(conn)
    pending = [(v, p) for v, p in discover_migrations(migrations_dir) if v > current]
    if pending:
        _backup_database_if_file(conn, current_version=current)

    for version, sql_path in pending:
        sql = sql_path.read_text(encoding="utf-8")
        conn.executescript(sql)
        conn.execute(f"PRAGMA user_version = {int(version)};")
        conn.commit()
        current = version

    fk_violations = conn.execute("PRAGMA foreign_key_check;").fetchall()
    if fk_violations:
        raise sqlite3.IntegrityError(f"Foreign key check failed after migrations: {fk_violations}")
    return current
