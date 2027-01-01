"""Core SQLite + sqlite-vec database exports and WAL lifecycle helpers."""

from __future__ import annotations

from pathlib import Path
import sqlite3

import tael_core  # noqa: F401

from database import DatabaseManager, EMBEDDING_DIM, serialize_f32_vector
from database.repositories import AgentRunsRepository


def checkpoint_wal(db_path: Path | str) -> None:
    """Truncate the SQLite WAL journal cleanly on shutdown."""
    path = Path(db_path)
    if not path.is_file():
        return
    conn = sqlite3.connect(str(path), timeout=5.0)
    try:
        conn.execute("PRAGMA wal_checkpoint(TRUNCATE);")
    finally:
        conn.close()


__all__ = [
    "AgentRunsRepository",
    "DatabaseManager",
    "EMBEDDING_DIM",
    "checkpoint_wal",
    "serialize_f32_vector",
]
