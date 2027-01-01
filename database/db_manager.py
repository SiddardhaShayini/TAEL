"""High-level DatabaseManager facade for TAEL AI v5."""

from __future__ import annotations

from pathlib import Path
import sqlite3
from typing import Optional

from database.connection import DEFAULT_DB_PATH, close_connection, open_connection
from database.migrations import apply_migrations, get_schema_version
from database.repositories import (
    AgentRunsRepository,
    AuditLogRepository,
    DocumentsRepository,
    EmbeddingsRepository,
    MemoriesRepository,
    MemoryEmbeddingsRepository,
    MessagesRepository,
    ModelsRepository,
    PromptHistoryRepository,
    SearchRepository,
    SessionsRepository,
    SettingsRepository,
    StatisticsRepository,
    ToolsPermissionsRepository,
    UsersRepository,
)


class DatabaseManager:
    """Manages SQLite + sqlite-vec lifecycle, migrations, and repositories."""

    def __init__(self, db_path: Path | str = DEFAULT_DB_PATH, *, load_vec: bool = True) -> None:
        self.db_path = Path(db_path)
        self.conn: Optional[sqlite3.Connection] = open_connection(self.db_path, load_vec=load_vec)
        self.schema_version = apply_migrations(self.conn)

        self.users = UsersRepository(self.conn)
        self.settings = SettingsRepository(self.conn)
        self.sessions = SessionsRepository(self.conn)
        self.messages = MessagesRepository(self.conn)
        self.memories = MemoriesRepository(self.conn)
        self.memory_embeddings = MemoryEmbeddingsRepository(self.conn)
        self.documents = DocumentsRepository(self.conn)
        self.embeddings = EmbeddingsRepository(self.conn)
        self.search = SearchRepository(self.conn)
        self.tools_permissions = ToolsPermissionsRepository(self.conn)
        self.audit_log = AuditLogRepository(self.conn)
        self.agent_runs = AgentRunsRepository(self.conn)
        self.models = ModelsRepository(self.conn)
        self.prompt_history = PromptHistoryRepository(self.conn)
        self.statistics = StatisticsRepository(self.conn)

    def current_version(self) -> int:
        if self.conn is None:
            raise RuntimeError("Database connection is closed")
        return get_schema_version(self.conn)

    def close(self) -> None:
        if self.conn is not None:
            close_connection(self.conn)
            self.conn = None

    def __enter__(self) -> "DatabaseManager":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()
