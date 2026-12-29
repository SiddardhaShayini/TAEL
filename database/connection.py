"""SQLite + sqlite-vec connection manager for TAEL AI v5."""

from __future__ import annotations

from pathlib import Path
import sqlite3
from typing import Optional

from config.config_loader import DATA_ROOT

DEFAULT_DB_PATH = DATA_ROOT / "database" / "tael.db"


class DatabaseConnectionError(RuntimeError):
    """Raised when opening or configuring SQLite / sqlite-vec fails."""


def _load_sqlite_vec(conn: sqlite3.Connection) -> None:
    """Load the sqlite-vec extension onto an open SQLite connection."""
    try:
        import sqlite_vec
    except ImportError as exc:
        raise DatabaseConnectionError(
            "sqlite-vec Python package is not installed. Run: python -m pip install -r requirements.txt"
        ) from exc

    if not hasattr(conn, "enable_load_extension"):
        raise DatabaseConnectionError("Python sqlite3 build does not support loadable extensions.")

    conn.enable_load_extension(True)
    try:
        sqlite_vec.load(conn)
    finally:
        conn.enable_load_extension(False)


def open_connection(db_path: Path | str = DEFAULT_DB_PATH, *, load_vec: bool = True) -> sqlite3.Connection:
    """Open a configured SQLite connection with WAL mode and foreign keys enabled."""
    resolved = Path(db_path)
    resolved.parent.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(str(resolved), timeout=10.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row

    # Enforce relational integrity, WAL concurrency, and bounded synchronous writes.
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA journal_mode = WAL;")
    conn.execute("PRAGMA synchronous = NORMAL;")
    conn.execute("PRAGMA busy_timeout = 5000;")

    if load_vec:
        _load_sqlite_vec(conn)

    return conn


def close_connection(conn: Optional[sqlite3.Connection]) -> None:
    """Checkpoint WAL and close the SQLite connection cleanly with no lock files left."""
    if conn is None:
        return
    try:
        # Flush WAL back into the main database file so -wal/-shm are cleaned up on close.
        conn.execute("PRAGMA wal_checkpoint(TRUNCATE);")
        conn.commit()
    except sqlite3.Error:
        pass
    finally:
        conn.close()
