"""TAEL AI v5 single-file SQLite + sqlite-vec database package."""

from database.connection import DEFAULT_DB_PATH, DatabaseConnectionError, close_connection, open_connection
from database.db_manager import DatabaseManager
from database.migrations import apply_migrations, get_schema_version
from database.repositories import EMBEDDING_DIM, serialize_f32_vector

__all__ = [
    "DEFAULT_DB_PATH",
    "DatabaseConnectionError",
    "DatabaseManager",
    "EMBEDDING_DIM",
    "apply_migrations",
    "close_connection",
    "get_schema_version",
    "open_connection",
    "serialize_f32_vector",
]
