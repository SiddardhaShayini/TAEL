"""Typed CRUD repositories for all 13 tables in database/tael.db."""

from __future__ import annotations

from datetime import datetime, timezone
import re
import sqlite3
import struct
from typing import Any, Iterable, Optional
import uuid

EMBEDDING_DIM = 384


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _new_id() -> str:
    return str(uuid.uuid4())


def _rows_to_dicts(rows: Iterable[sqlite3.Row]) -> list[dict[str, Any]]:
    return [dict(r) for r in rows]


def serialize_f32_vector(vector: Iterable[float], expected_dim: int = EMBEDDING_DIM) -> bytes:
    """Validate dimension and pack a float vector into little-endian float32 bytes for sqlite-vec."""
    values = [float(v) for v in vector]
    if len(values) != expected_dim:
        raise ValueError(f"Expected {expected_dim}-dim vector, got {len(values)}")
    return struct.pack(f"<{expected_dim}f", *values)


class UsersRepository:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn

    def create(self, display_name: str = "User", user_id: Optional[str] = None) -> dict[str, Any]:
        uid = user_id or _new_id()
        now = _utc_now()
        self.conn.execute(
            "INSERT INTO users (id, display_name, created_at) VALUES (?, ?, ?)",
            (uid, display_name, now),
        )
        self.conn.commit()
        return self.get(uid)  # type: ignore[return-value]

    def get(self, user_id: str) -> Optional[dict[str, Any]]:
        row = self.conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        return dict(row) if row else None

    def ensure_default_user(self, user_id: str = "default", display_name: str = "User") -> dict[str, Any]:
        existing = self.get(user_id)
        if existing is not None:
            return existing
        return self.create(display_name=display_name, user_id=user_id)

    def update(self, user_id: str, display_name: str) -> Optional[dict[str, Any]]:
        self.conn.execute("UPDATE users SET display_name = ? WHERE id = ?", (display_name, user_id))
        self.conn.commit()
        return self.get(user_id)

    def delete(self, user_id: str) -> bool:
        cur = self.conn.execute("DELETE FROM users WHERE id = ?", (user_id,))
        self.conn.commit()
        return cur.rowcount > 0


class SettingsRepository:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn

    def set(self, key: str, value: str) -> dict[str, Any]:
        now = _utc_now()
        self.conn.execute(
            """
            INSERT INTO settings (key, value, updated_at) VALUES (?, ?, ?)
            ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
            """,
            (key, value, now),
        )
        self.conn.commit()
        return self.get(key)  # type: ignore[return-value]

    def get(self, key: str) -> Optional[dict[str, Any]]:
        row = self.conn.execute("SELECT * FROM settings WHERE key = ?", (key,)).fetchone()
        return dict(row) if row else None

    def get_value(self, key: str, default: Optional[str] = None) -> Optional[str]:
        row = self.get(key)
        return row["value"] if row else default

    def list_all(self) -> list[dict[str, Any]]:
        rows = self.conn.execute("SELECT * FROM settings ORDER BY key ASC").fetchall()
        return _rows_to_dicts(rows)

    def delete(self, key: str) -> bool:
        cur = self.conn.execute("DELETE FROM settings WHERE key = ?", (key,))
        self.conn.commit()
        return cur.rowcount > 0


class SessionsRepository:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn

    def create(
        self,
        user_id: str,
        title: str,
        model_id: Optional[str] = None,
        session_id: Optional[str] = None,
    ) -> dict[str, Any]:
        sid = session_id or _new_id()
        now = _utc_now()
        self.conn.execute(
            """
            INSERT INTO chat_sessions (id, user_id, title, model_id, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (sid, user_id, title, model_id, now, now),
        )
        self.conn.commit()
        return self.get(sid)  # type: ignore[return-value]

    def get(self, session_id: str) -> Optional[dict[str, Any]]:
        row = self.conn.execute("SELECT * FROM chat_sessions WHERE id = ?", (session_id,)).fetchone()
        return dict(row) if row else None

    def list_by_user(self, user_id: str, limit: int = 100) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT * FROM chat_sessions WHERE user_id = ? ORDER BY updated_at DESC LIMIT ?",
            (user_id, limit),
        ).fetchall()
        return _rows_to_dicts(rows)

    def update(
        self,
        session_id: str,
        *,
        title: Optional[str] = None,
        model_id: Optional[str] = None,
    ) -> Optional[dict[str, Any]]:
        existing = self.get(session_id)
        if existing is None:
            return None
        new_title = title if title is not None else existing["title"]
        new_model = model_id if model_id is not None else existing["model_id"]
        now = _utc_now()
        self.conn.execute(
            "UPDATE chat_sessions SET title = ?, model_id = ?, updated_at = ? WHERE id = ?",
            (new_title, new_model, now, session_id),
        )
        self.conn.commit()
        return self.get(session_id)

    def delete(self, session_id: str) -> bool:
        cur = self.conn.execute("DELETE FROM chat_sessions WHERE id = ?", (session_id,))
        self.conn.commit()
        return cur.rowcount > 0


class MessagesRepository:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn

    def create(
        self,
        session_id: str,
        role: str,
        content: str,
        *,
        enhanced_prompt: Optional[str] = None,
        token_count: int = 0,
        message_id: Optional[str] = None,
    ) -> dict[str, Any]:
        mid = message_id or _new_id()
        now = _utc_now()
        self.conn.execute(
            """
            INSERT INTO messages (id, session_id, role, content, enhanced_prompt, token_count, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (mid, session_id, role, content, enhanced_prompt, token_count, now),
        )
        self.conn.execute(
            "UPDATE chat_sessions SET updated_at = ? WHERE id = ?",
            (now, session_id),
        )
        self.conn.commit()
        return self.get(mid)  # type: ignore[return-value]

    def get(self, message_id: str) -> Optional[dict[str, Any]]:
        row = self.conn.execute("SELECT * FROM messages WHERE id = ?", (message_id,)).fetchone()
        return dict(row) if row else None

    def list_by_session(self, session_id: str, limit: int = 500) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT * FROM messages WHERE session_id = ? ORDER BY created_at ASC, rowid ASC LIMIT ?",
            (session_id, limit),
        ).fetchall()
        return _rows_to_dicts(rows)

    def delete(self, message_id: str) -> bool:
        cur = self.conn.execute("DELETE FROM messages WHERE id = ?", (message_id,))
        self.conn.commit()
        return cur.rowcount > 0


class MemoriesRepository:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn

    def create(
        self,
        user_id: str,
        category: str,
        content: str,
        *,
        source_session_id: Optional[str] = None,
        memory_id: Optional[str] = None,
        source_type: str = "auto_pattern",
        confidence: float = 1.0,
    ) -> dict[str, Any]:
        mid = memory_id or _new_id()
        now = _utc_now()
        self.conn.execute(
            """
            INSERT INTO memories (
                id, user_id, category, content, source_session_id,
                source_type, confidence, created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (mid, user_id, category, content, source_session_id, source_type, float(confidence), now, now),
        )
        self.conn.commit()
        return self.get(mid)  # type: ignore[return-value]

    def get(self, memory_id: str) -> Optional[dict[str, Any]]:
        row = self.conn.execute("SELECT * FROM memories WHERE id = ?", (memory_id,)).fetchone()
        return dict(row) if row else None

    def list_by_user(self, user_id: str, category: Optional[str] = None) -> list[dict[str, Any]]:
        if category is not None:
            rows = self.conn.execute(
                "SELECT * FROM memories WHERE user_id = ? AND category = ? ORDER BY updated_at DESC",
                (user_id, category),
            ).fetchall()
        else:
            rows = self.conn.execute(
                "SELECT * FROM memories WHERE user_id = ? ORDER BY updated_at DESC",
                (user_id,),
            ).fetchall()
        return _rows_to_dicts(rows)

    def update(self, memory_id: str, content: str, category: Optional[str] = None) -> Optional[dict[str, Any]]:
        existing = self.get(memory_id)
        if existing is None:
            return None
        new_category = category if category is not None else existing["category"]
        now = _utc_now()
        self.conn.execute(
            "UPDATE memories SET content = ?, category = ?, updated_at = ? WHERE id = ?",
            (content, new_category, now, memory_id),
        )
        self.conn.commit()
        return self.get(memory_id)

    def delete(self, memory_id: str) -> bool:
        # Clean up sqlite-vec virtual table row first (vec0 does not participate in ON DELETE CASCADE).
        self.conn.execute("DELETE FROM memory_embeddings WHERE memory_id = ?", (memory_id,))
        cur = self.conn.execute("DELETE FROM memories WHERE id = ?", (memory_id,))
        self.conn.commit()
        return cur.rowcount > 0


class MemoryEmbeddingsRepository:
    """Vector similarity repository for long-term & personal memories (384-dim float32)."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn

    def upsert(self, memory_id: str, vector: Iterable[float]) -> None:
        blob = serialize_f32_vector(vector)
        self.conn.execute("DELETE FROM memory_embeddings WHERE memory_id = ?", (memory_id,))
        self.conn.execute(
            "INSERT INTO memory_embeddings (memory_id, embedding) VALUES (?, ?)",
            (memory_id, blob),
        )
        self.conn.commit()

    def search_top_k(
        self,
        query_vector: Iterable[float],
        *,
        user_id: str = "default",
        categories: Optional[list[str]] = None,
        k: int = 12,
    ) -> list[dict[str, Any]]:
        if k <= 0:
            return []
        blob = serialize_f32_vector(query_vector)
        rows = self.conn.execute(
            """
            SELECT
                me.memory_id,
                me.distance,
                m.user_id,
                m.category,
                m.content,
                m.source_type,
                m.confidence,
                m.updated_at
            FROM memory_embeddings AS me
            JOIN memories AS m ON m.id = me.memory_id
            WHERE me.embedding MATCH ? AND k = ?
            ORDER BY me.distance ASC
            """,
            (blob, max(k * 3, 24)),
        ).fetchall()
        results: list[dict[str, Any]] = []
        for row in rows:
            item = dict(row)
            if item["user_id"] != user_id:
                continue
            if categories is not None and item["category"] not in categories:
                continue
            results.append(item)
            if len(results) >= k:
                break
        return results

    def delete(self, memory_id: str) -> bool:
        cur = self.conn.execute("DELETE FROM memory_embeddings WHERE memory_id = ?", (memory_id,))
        self.conn.commit()
        return cur.rowcount > 0


class DocumentsRepository:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn

    def create(
        self,
        filename: str,
        file_path: str,
        mime_type: str,
        file_size_bytes: int,
        status: str = "pending",
        document_id: Optional[str] = None,
        file_hash: str = "",
    ) -> dict[str, Any]:
        did = document_id or _new_id()
        now = _utc_now()
        self.conn.execute(
            """
            INSERT INTO documents (id, filename, file_path, mime_type, file_size_bytes, status, file_hash, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (did, filename, file_path, mime_type, file_size_bytes, status, file_hash, now),
        )
        self.conn.commit()
        return self.get(did)  # type: ignore[return-value]

    def find_by_hash(self, file_hash: str) -> Optional[dict[str, Any]]:
        if not file_hash:
            return None
        row = self.conn.execute(
            "SELECT * FROM documents WHERE file_hash = ? AND status = 'indexed' LIMIT 1",
            (file_hash,),
        ).fetchone()
        return dict(row) if row else None

    def get(self, document_id: str) -> Optional[dict[str, Any]]:
        row = self.conn.execute("SELECT * FROM documents WHERE id = ?", (document_id,)).fetchone()
        return dict(row) if row else None

    def list_all(self) -> list[dict[str, Any]]:
        rows = self.conn.execute("SELECT * FROM documents ORDER BY created_at DESC").fetchall()
        return _rows_to_dicts(rows)

    def update_status(self, document_id: str, status: str) -> Optional[dict[str, Any]]:
        self.conn.execute("UPDATE documents SET status = ? WHERE id = ?", (status, document_id))
        self.conn.commit()
        return self.get(document_id)

    def delete(self, document_id: str) -> bool:
        # Clean up sqlite-vec virtual table rows tied to this document's chunks before cascade delete.
        chunk_rows = self.conn.execute(
            "SELECT id FROM document_chunks WHERE document_id = ?", (document_id,)
        ).fetchall()
        for row in chunk_rows:
            self.conn.execute("DELETE FROM embeddings WHERE chunk_id = ?", (row["id"],))
        cur = self.conn.execute("DELETE FROM documents WHERE id = ?", (document_id,))
        self.conn.commit()
        return cur.rowcount > 0

    def add_chunk(
        self,
        document_id: str,
        chunk_index: int,
        content: str,
        token_count: int = 0,
        chunk_id: Optional[str] = None,
        page_number: Optional[int] = None,
        section_title: Optional[str] = None,
    ) -> dict[str, Any]:
        cid = chunk_id or _new_id()
        self.conn.execute(
            """
            INSERT INTO document_chunks (id, document_id, chunk_index, content, token_count, page_number, section_title)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (cid, document_id, chunk_index, content, token_count, page_number, section_title),
        )
        self.conn.commit()
        row = self.conn.execute("SELECT * FROM document_chunks WHERE id = ?", (cid,)).fetchone()
        return dict(row)  # type: ignore[arg-type]

    def list_chunks(self, document_id: str) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT * FROM document_chunks WHERE document_id = ? ORDER BY chunk_index ASC",
            (document_id,),
        ).fetchall()
        return _rows_to_dicts(rows)


class EmbeddingsRepository:
    """Vector similarity repository backed by sqlite-vec (384-dim float32)."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn

    def upsert(self, chunk_id: str, vector: Iterable[float]) -> None:
        blob = serialize_f32_vector(vector)
        # vec0 primary key replacement: delete first if present, then insert.
        self.conn.execute("DELETE FROM embeddings WHERE chunk_id = ?", (chunk_id,))
        self.conn.execute(
            "INSERT INTO embeddings (chunk_id, embedding) VALUES (?, ?)",
            (chunk_id, blob),
        )
        self.conn.commit()

    def search_top_k(
        self,
        query_vector: Iterable[float],
        k: int = 4,
        *,
        document_id: Optional[str] = None,
    ) -> list[dict[str, Any]]:
        if k <= 0:
            return []
        blob = serialize_f32_vector(query_vector)
        if document_id is not None:
            # Fetch a wider candidate set from vec0 and filter to the focused document.
            rows = self.conn.execute(
                """
                SELECT
                    e.chunk_id,
                    e.distance,
                    dc.document_id,
                    dc.chunk_index,
                    dc.content,
                    dc.token_count,
                    dc.page_number,
                    dc.section_title,
                    d.filename
                FROM embeddings AS e
                JOIN document_chunks AS dc ON dc.id = e.chunk_id
                JOIN documents AS d ON d.id = dc.document_id
                WHERE e.embedding MATCH ? AND k = ?
                ORDER BY e.distance ASC
                """,
                (blob, max(k * 10, 40)),
            ).fetchall()
            filtered = [dict(r) for r in rows if r["document_id"] == document_id]
            return filtered[:k]

        rows = self.conn.execute(
            """
            SELECT
                e.chunk_id,
                e.distance,
                dc.document_id,
                dc.chunk_index,
                dc.content,
                dc.token_count,
                dc.page_number,
                dc.section_title,
                d.filename
            FROM embeddings AS e
            JOIN document_chunks AS dc ON dc.id = e.chunk_id
            JOIN documents AS d ON d.id = dc.document_id
            WHERE e.embedding MATCH ? AND k = ?
            ORDER BY e.distance ASC
            """,
            (blob, k),
        ).fetchall()
        return _rows_to_dicts(rows)

    def delete(self, chunk_id: str) -> bool:
        cur = self.conn.execute("DELETE FROM embeddings WHERE chunk_id = ?", (chunk_id,))
        self.conn.commit()
        return cur.rowcount > 0


def _build_fts_query(raw_query: str) -> str:
    """Convert arbitrary user text into a safe FTS5 MATCH expression."""
    tokens = re.findall(r"[A-Za-z0-9_]+", raw_query.strip())
    if not tokens:
        return ""
    # Deduplicate while preserving order; quote each token to avoid operator syntax errors.
    unique = list(dict.fromkeys(tokens[:16]))
    return " OR ".join(f'"{t}"' for t in unique)


class SearchRepository:
    """FTS5 keyword search across document chunks, chat messages, and memories."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn

    def search_chunks_fts(
        self,
        query: str,
        *,
        limit: int = 20,
        document_id: Optional[str] = None,
    ) -> list[dict[str, Any]]:
        fts_query = _build_fts_query(query)
        if not fts_query or limit <= 0:
            return []
        if document_id is not None:
            rows = self.conn.execute(
                """
                SELECT
                    dc.id AS chunk_id,
                    dc.document_id,
                    dc.chunk_index,
                    dc.content,
                    dc.token_count,
                    dc.page_number,
                    dc.section_title,
                    d.filename,
                    bm25(chunks_fts) AS bm25_score
                FROM chunks_fts
                JOIN document_chunks AS dc ON dc.rowid = chunks_fts.rowid
                JOIN documents AS d ON d.id = dc.document_id
                WHERE chunks_fts MATCH ? AND dc.document_id = ?
                ORDER BY bm25(chunks_fts) ASC
                LIMIT ?
                """,
                (fts_query, document_id, limit),
            ).fetchall()
        else:
            rows = self.conn.execute(
                """
                SELECT
                    dc.id AS chunk_id,
                    dc.document_id,
                    dc.chunk_index,
                    dc.content,
                    dc.token_count,
                    dc.page_number,
                    dc.section_title,
                    d.filename,
                    bm25(chunks_fts) AS bm25_score
                FROM chunks_fts
                JOIN document_chunks AS dc ON dc.rowid = chunks_fts.rowid
                JOIN documents AS d ON d.id = dc.document_id
                WHERE chunks_fts MATCH ?
                ORDER BY bm25(chunks_fts) ASC
                LIMIT ?
                """,
                (fts_query, limit),
            ).fetchall()
        return _rows_to_dicts(rows)

    def search_messages_fts(
        self,
        query: str,
        *,
        user_id: str = "default",
        limit: int = 20,
    ) -> list[dict[str, Any]]:
        fts_query = _build_fts_query(query)
        if not fts_query or limit <= 0:
            return []
        rows = self.conn.execute(
            """
            SELECT
                m.id AS message_id,
                m.session_id,
                m.role,
                m.content,
                m.created_at,
                cs.title AS session_title,
                bm25(messages_fts) AS bm25_score
            FROM messages_fts
            JOIN messages AS m ON m.rowid = messages_fts.rowid
            JOIN chat_sessions AS cs ON cs.id = m.session_id
            WHERE messages_fts MATCH ? AND cs.user_id = ?
            ORDER BY bm25(messages_fts) ASC
            LIMIT ?
            """,
            (fts_query, user_id, limit),
        ).fetchall()
        return _rows_to_dicts(rows)

    def search_memories_fts(
        self,
        query: str,
        *,
        user_id: str = "default",
        categories: Optional[list[str]] = None,
        limit: int = 20,
    ) -> list[dict[str, Any]]:
        fts_query = _build_fts_query(query)
        if not fts_query or limit <= 0:
            return []
        rows = self.conn.execute(
            """
            SELECT
                mem.id AS memory_id,
                mem.category,
                mem.content,
                mem.updated_at,
                bm25(memories_fts) AS bm25_score
            FROM memories_fts
            JOIN memories AS mem ON mem.rowid = memories_fts.rowid
            WHERE memories_fts MATCH ? AND mem.user_id = ?
            ORDER BY bm25(memories_fts) ASC
            LIMIT ?
            """,
            (fts_query, user_id, max(limit * 2, 20)),
        ).fetchall()
        results: list[dict[str, Any]] = []
        for row in rows:
            item = dict(row)
            if categories is not None and item["category"] not in categories:
                continue
            results.append(item)
            if len(results) >= limit:
                break
        return results


class ToolsPermissionsRepository:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn

    def register_tool(
        self,
        name: str,
        description: str,
        risk_level: str,
        enabled: bool = True,
    ) -> dict[str, Any]:
        self.conn.execute(
            """
            INSERT INTO tools (name, description, risk_level, enabled)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(name) DO UPDATE SET
                description = excluded.description,
                risk_level = excluded.risk_level,
                enabled = excluded.enabled
            """,
            (name, description, risk_level, int(enabled)),
        )
        self.conn.commit()
        row = self.conn.execute("SELECT * FROM tools WHERE name = ?", (name,)).fetchone()
        return dict(row)  # type: ignore[arg-type]

    def list_tools(self) -> list[dict[str, Any]]:
        rows = self.conn.execute("SELECT * FROM tools ORDER BY name ASC").fetchall()
        return _rows_to_dicts(rows)

    def set_permission(
        self,
        tool_name: str,
        scope: str,
        decision: str,
        permission_id: Optional[str] = None,
    ) -> dict[str, Any]:
        pid = permission_id or _new_id()
        now = _utc_now()
        self.conn.execute(
            """
            INSERT INTO permissions (id, tool_name, scope, decision, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (pid, tool_name, scope, decision, now),
        )
        self.conn.commit()
        row = self.conn.execute("SELECT * FROM permissions WHERE id = ?", (pid,)).fetchone()
        return dict(row)  # type: ignore[arg-type]

    def get_latest_permission(self, tool_name: str, scope: str) -> Optional[dict[str, Any]]:
        row = self.conn.execute(
            """
            SELECT * FROM permissions
            WHERE tool_name = ? AND scope = ?
            ORDER BY created_at DESC, rowid DESC
            LIMIT 1
            """,
            (tool_name, scope),
        ).fetchone()
        return dict(row) if row else None


    def list_permissions(self) -> list[dict[str, Any]]:
        rows = self.conn.execute("SELECT * FROM permissions ORDER BY created_at DESC").fetchall()
        return _rows_to_dicts(rows)

    def delete_permission(self, permission_id: str) -> bool:
        cur = self.conn.execute("DELETE FROM permissions WHERE id = ?", (permission_id,))
        self.conn.commit()
        return cur.rowcount > 0


class AuditLogRepository:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn

    def record(
        self,
        action: str,
        decision: str,
        *,
        tool_name: Optional[str] = None,
        scope: Optional[str] = None,
        detail: Optional[str] = None,
    ) -> dict[str, Any]:
        aid = _new_id()
        now = _utc_now()
        self.conn.execute(
            """
            INSERT INTO audit_log (id, action, tool_name, scope, decision, detail, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (aid, action, tool_name, scope, decision, detail, now),
        )
        self.conn.commit()
        row = self.conn.execute("SELECT * FROM audit_log WHERE id = ?", (aid,)).fetchone()
        return dict(row)  # type: ignore[arg-type]

    def list_recent(self, limit: int = 50) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT * FROM audit_log ORDER BY created_at DESC, rowid DESC LIMIT ?",
            (limit,),
        ).fetchall()
        return _rows_to_dicts(rows)


class AgentRunsRepository:
    """SQLite persistence for TAEL Agent runs, per-step checkpoints, and artifacts (v6.2)."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn

    def upsert_run(
        self,
        run_id: str,
        *,
        goal: str,
        state: str,
        plan_json: str,
        session_id: Optional[str] = None,
        workspace: Optional[str] = None,
        summary: str = "",
        error: Optional[str] = None,
    ) -> dict[str, Any]:
        now = _utc_now()
        self.conn.execute(
            """
            INSERT INTO agent_runs (
                id, session_id, goal, workspace, state, plan_json, summary, error, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                session_id = excluded.session_id,
                goal = excluded.goal,
                workspace = excluded.workspace,
                state = excluded.state,
                plan_json = excluded.plan_json,
                summary = excluded.summary,
                error = excluded.error,
                updated_at = excluded.updated_at
            """,
            (run_id, session_id, goal, workspace, state, plan_json, summary, error, now, now),
        )
        self.conn.commit()
        row = self.conn.execute("SELECT * FROM agent_runs WHERE id = ?", (run_id,)).fetchone()
        return dict(row)  # type: ignore[arg-type]

    def upsert_step(
        self,
        run_id: str,
        step_index: int,
        *,
        action: str,
        status: str,
        description: str = "",
        tool_name: Optional[str] = None,
        args_json: str = "{}",
        result_summary: Optional[str] = None,
        started_at: Optional[str] = None,
        finished_at: Optional[str] = None,
    ) -> dict[str, Any]:
        sid = _new_id()
        now = _utc_now()
        if status == "running" and started_at is None:
            started_at = now
        if status in ("completed", "failed", "skipped") and finished_at is None:
            finished_at = now
        self.conn.execute(
            """
            INSERT INTO agent_run_steps (
                id, run_id, step_index, action, tool_name, description,
                status, args_json, result_summary, started_at, finished_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(run_id, step_index) DO UPDATE SET
                action = excluded.action,
                tool_name = excluded.tool_name,
                description = excluded.description,
                status = excluded.status,
                args_json = excluded.args_json,
                result_summary = COALESCE(excluded.result_summary, agent_run_steps.result_summary),
                started_at = COALESCE(agent_run_steps.started_at, excluded.started_at),
                finished_at = COALESCE(excluded.finished_at, agent_run_steps.finished_at)
            """,
            (
                sid,
                run_id,
                int(step_index),
                action,
                tool_name,
                description,
                status,
                args_json,
                result_summary,
                started_at,
                finished_at,
            ),
        )
        self.conn.commit()
        row = self.conn.execute(
            "SELECT * FROM agent_run_steps WHERE run_id = ? AND step_index = ?",
            (run_id, int(step_index)),
        ).fetchone()
        return dict(row)  # type: ignore[arg-type]

    def add_artifact(
        self,
        run_id: str,
        *,
        kind: str,
        title: str,
        content_or_path: str,
    ) -> dict[str, Any]:
        aid = _new_id()
        now = _utc_now()
        self.conn.execute(
            """
            INSERT INTO agent_artifacts (id, run_id, kind, title, content_or_path, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (aid, run_id, kind, title, content_or_path, now),
        )
        self.conn.commit()
        row = self.conn.execute("SELECT * FROM agent_artifacts WHERE id = ?", (aid,)).fetchone()
        return dict(row)  # type: ignore[arg-type]

    def list_runs(self, limit: int = 50) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT * FROM agent_runs ORDER BY updated_at DESC, rowid DESC LIMIT ?",
            (max(1, min(500, int(limit))),),
        ).fetchall()
        return _rows_to_dicts(rows)

    def get_run(self, run_id: str) -> Optional[dict[str, Any]]:
        row = self.conn.execute("SELECT * FROM agent_runs WHERE id = ?", (run_id,)).fetchone()
        if not row:
            return None
        run_dict = dict(row)
        steps = self.conn.execute(
            "SELECT * FROM agent_run_steps WHERE run_id = ? ORDER BY step_index ASC",
            (run_id,),
        ).fetchall()
        artifacts = self.conn.execute(
            "SELECT * FROM agent_artifacts WHERE run_id = ? ORDER BY created_at ASC, rowid ASC",
            (run_id,),
        ).fetchall()
        run_dict["steps"] = _rows_to_dicts(steps)
        run_dict["artifacts"] = _rows_to_dicts(artifacts)
        return run_dict

    def delete_run(self, run_id: str) -> bool:
        cur = self.conn.execute("DELETE FROM agent_runs WHERE id = ?", (run_id,))
        self.conn.commit()
        return cur.rowcount > 0


class ModelsRepository:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn

    def register(
        self,
        model_id: str,
        name: str,
        file_path: str,
        *,
        quantization: Optional[str] = None,
        context_length: int = 4096,
        is_default: bool = False,
    ) -> dict[str, Any]:
        if is_default:
            self.conn.execute("UPDATE models SET is_default = 0")
        self.conn.execute(
            """
            INSERT INTO models (id, name, file_path, quantization, context_length, is_default)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                name = excluded.name,
                file_path = excluded.file_path,
                quantization = excluded.quantization,
                context_length = excluded.context_length,
                is_default = excluded.is_default
            """,
            (model_id, name, file_path, quantization, context_length, int(is_default)),
        )
        self.conn.commit()
        return self.get(model_id)  # type: ignore[return-value]

    def get(self, model_id: str) -> Optional[dict[str, Any]]:
        row = self.conn.execute("SELECT * FROM models WHERE id = ?", (model_id,)).fetchone()
        return dict(row) if row else None

    def get_default(self) -> Optional[dict[str, Any]]:
        row = self.conn.execute("SELECT * FROM models WHERE is_default = 1 LIMIT 1").fetchone()
        return dict(row) if row else None

    def list_all(self) -> list[dict[str, Any]]:
        rows = self.conn.execute("SELECT * FROM models ORDER BY is_default DESC, name ASC").fetchall()
        return _rows_to_dicts(rows)

    def delete(self, model_id: str) -> bool:
        cur = self.conn.execute("DELETE FROM models WHERE id = ?", (model_id,))
        self.conn.commit()
        return cur.rowcount > 0


class PromptHistoryRepository:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn

    def record(
        self,
        original_prompt: str,
        enhanced_prompt: str,
        accepted: bool,
        history_id: Optional[str] = None,
    ) -> dict[str, Any]:
        hid = history_id or _new_id()
        now = _utc_now()
        self.conn.execute(
            """
            INSERT INTO prompt_history (id, original_prompt, enhanced_prompt, accepted, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (hid, original_prompt, enhanced_prompt, int(accepted), now),
        )
        self.conn.commit()
        row = self.conn.execute("SELECT * FROM prompt_history WHERE id = ?", (hid,)).fetchone()
        return dict(row)  # type: ignore[arg-type]

    def list_recent(self, limit: int = 50) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT * FROM prompt_history ORDER BY created_at DESC LIMIT ?", (limit,)
        ).fetchall()
        return _rows_to_dicts(rows)


class StatisticsRepository:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn

    def record(
        self,
        tokens_generated: int,
        tokens_per_second: float,
        peak_ram_mb: float,
        *,
        session_id: Optional[str] = None,
        model_id: Optional[str] = None,
        stat_id: Optional[str] = None,
    ) -> dict[str, Any]:
        sid = stat_id or _new_id()
        now = _utc_now()
        self.conn.execute(
            """
            INSERT INTO statistics (id, session_id, model_id, tokens_generated, tokens_per_second, peak_ram_mb, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (sid, session_id, model_id, tokens_generated, tokens_per_second, peak_ram_mb, now),
        )
        self.conn.commit()
        row = self.conn.execute("SELECT * FROM statistics WHERE id = ?", (sid,)).fetchone()
        return dict(row)  # type: ignore[arg-type]

    def list_recent(self, limit: int = 50) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT * FROM statistics ORDER BY created_at DESC LIMIT ?", (limit,)
        ).fetchall()
        return _rows_to_dicts(rows)
