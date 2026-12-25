"""Unit & integration tests for Phase 2: SQLite (tael.db) + sqlite-vec storage layer."""

from __future__ import annotations

import math
from pathlib import Path
import tempfile
import unittest

from database import EMBEDDING_DIM, DatabaseManager, serialize_f32_vector


def _unit_vector(hot_index: int, dim: int = EMBEDDING_DIM) -> list[float]:
    vec = [0.0] * dim
    vec[hot_index] = 1.0
    return vec


class TestDatabaseLayer(unittest.TestCase):
    def test_migrations_create_all_13_tables_and_wal(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "tael.db"
            with DatabaseManager(db_path) as db:
                self.assertGreaterEqual(db.current_version(), 2)
                mode_row = db.conn.execute("PRAGMA journal_mode;").fetchone()  # type: ignore[union-attr]
                self.assertEqual(mode_row[0].lower(), "wal")

                rows = db.conn.execute(  # type: ignore[union-attr]
                    "SELECT name FROM sqlite_master WHERE type IN ('table', 'view') ORDER BY name"
                ).fetchall()
                names = {r["name"] for r in rows}
                expected_tables = {
                    "users",
                    "settings",
                    "chat_sessions",
                    "messages",
                    "memories",
                    "documents",
                    "document_chunks",
                    "embeddings",
                    "tools",
                    "permissions",
                    "models",
                    "prompt_history",
                    "statistics",
                }
                self.assertTrue(expected_tables.issubset(names), f"Missing tables: {expected_tables - names}")

            # After context exit, WAL files should be checkpointed/removed cleanly
            self.assertFalse(Path(f"{db_path}-wal").exists() and Path(f"{db_path}-wal").stat().st_size > 0)

    def test_crud_and_cascade_deletes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "tael.db"
            with DatabaseManager(db_path) as db:
                user = db.users.ensure_default_user("u1", "Siddardha")
                self.assertEqual(user["display_name"], "Siddardha")
                db.users.update("u1", "Sid")
                self.assertEqual(db.users.get("u1")["display_name"], "Sid")  # type: ignore[index]

                db.settings.set("remember_chats", "true")
                self.assertEqual(db.settings.get_value("remember_chats"), "true")

                model = db.models.register(
                    "ministral-3-3b-q4_k_m",
                    "Ministral-3-3B-Instruct Q4_K_M",
                    "ai/models/Ministral-3-3B-Instruct-Q4_K_M.gguf",
                    quantization="Q4_K_M",
                    is_default=True,
                )
                self.assertEqual(db.models.get_default()["id"], model["id"])  # type: ignore[index]

                session = db.sessions.create("u1", "First Session", model_id=model["id"])
                m1 = db.messages.create(session["id"], "user", "Hello TAEL", token_count=3)
                m2 = db.messages.create(session["id"], "assistant", "Hi there!", token_count=3)
                self.assertEqual(len(db.messages.list_by_session(session["id"])), 2)

                # Cascade delete session -> deletes messages
                self.assertTrue(db.sessions.delete(session["id"]))
                self.assertIsNone(db.messages.get(m1["id"]))
                self.assertIsNone(db.messages.get(m2["id"]))

                # Memories CRUD
                mem = db.memories.create("u1", "preference", "Prefers concise Python code")
                db.memories.update(mem["id"], "Prefers concise, typed Python code")
                self.assertIn("typed", db.memories.get(mem["id"])["content"])  # type: ignore[index]
                self.assertTrue(db.memories.delete(mem["id"]))

                # Tools & Permissions CRUD + cascade
                tool = db.tools_permissions.register_tool("file_reader", "Read workspace files", "read_only")
                perm = db.tools_permissions.set_permission(tool["name"], "d:/TAEL_AI_V5", "always_allow")
                self.assertEqual(
                    db.tools_permissions.get_latest_permission(tool["name"], "d:/TAEL_AI_V5")["decision"],  # type: ignore[index]
                    "always_allow",
                )
                self.assertTrue(db.tools_permissions.delete_permission(perm["id"]))

                # Prompt history & statistics
                ph = db.prompt_history.record("fix bug", "Identify and fix the bug in...", True)
                self.assertEqual(ph["accepted"], 1)
                self.assertEqual(len(db.prompt_history.list_recent()), 1)

                st = db.statistics.record(tokens_generated=120, tokens_per_second=14.2, peak_ram_mb=2850.5)
                self.assertAlmostEqual(st["tokens_per_second"], 14.2)
                self.assertEqual(len(db.statistics.list_recent()), 1)

    def test_sqlite_vec_top_k_search_and_document_cascade(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "tael.db"
            with DatabaseManager(db_path) as db:
                doc = db.documents.create(
                    "architecture.pdf",
                    "documents/architecture.pdf",
                    "application/pdf",
                    1024,
                    status="indexed",
                )
                c1 = db.documents.add_chunk(doc["id"], 0, "TAEL runs locally using llama.cpp", token_count=8)
                c2 = db.documents.add_chunk(doc["id"], 1, "SQLite with sqlite-vec stores embeddings", token_count=7)
                c3 = db.documents.add_chunk(doc["id"], 2, "Windows 11 8GB RAM Intel i5 baseline", token_count=8)

                db.embeddings.upsert(c1["id"], _unit_vector(0))
                db.embeddings.upsert(c2["id"], _unit_vector(1))
                # Blended vector closer to axis 1 than axis 0
                blended = [0.0] * EMBEDDING_DIM
                blended[0] = math.sqrt(0.1)
                blended[1] = math.sqrt(0.9)
                db.embeddings.upsert(c3["id"], blended)

                results = db.embeddings.search_top_k(_unit_vector(1), k=2)
                self.assertEqual(len(results), 2)
                self.assertEqual(results[0]["chunk_id"], c2["id"])
                self.assertEqual(results[1]["chunk_id"], c3["id"])
                self.assertEqual(results[0]["filename"], "architecture.pdf")

                # Deleting document cleans up chunks and vector rows
                self.assertTrue(db.documents.delete(doc["id"]))
                self.assertEqual(len(db.documents.list_chunks(doc["id"])), 0)
                self.assertEqual(len(db.embeddings.search_top_k(_unit_vector(1), k=2)), 0)

    def test_vector_dimension_validation(self) -> None:
        with self.assertRaises(ValueError):
            serialize_f32_vector([0.1, 0.2, 0.3])


if __name__ == "__main__":
    unittest.main()
