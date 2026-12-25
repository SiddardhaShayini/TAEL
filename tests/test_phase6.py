"""Unit & integration tests for Phase 6: Three-Tier Memory System & Privacy Controls."""

from __future__ import annotations

from pathlib import Path
import tempfile
import unittest

from ai.engine import AIEngine
from ai.memory import MemoryManager
from config import load_config
from database import DatabaseManager


class TestMemorySystem(unittest.TestCase):
    def test_default_privacy_switches_and_persistence(self) -> None:
        cfg = load_config(user_path=None)
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "tael.db"
            with DatabaseManager(db_path) as db:
                mgr = MemoryManager(db, cfg)
                s = mgr.get_settings()
                self.assertTrue(s.remember_chats)
                self.assertFalse(s.remember_personal_info)
                self.assertFalse(s.remember_long_term)

                mgr.update_settings(remember_personal_info=True)

            # Re-open DB and verify setting persisted
            with DatabaseManager(db_path) as db:
                mgr2 = MemoryManager(db, cfg)
                s2 = mgr2.get_settings()
                self.assertTrue(s2.remember_chats)
                self.assertTrue(s2.remember_personal_info)
                self.assertFalse(s2.remember_long_term)

    def test_remember_chats_off_leaves_zero_db_rows(self) -> None:
        cfg = load_config(user_path=None)
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "tael.db"
            with DatabaseManager(db_path) as db:
                mgr = MemoryManager(db, cfg)
                mgr.update_settings(remember_chats=False)

                sess = mgr.create_session("Private Session")
                self.assertTrue(sess["ephemeral"])
                m1 = mgr.add_message(sess["id"], "user", "Secret question")
                m2 = mgr.add_message(sess["id"], "assistant", "Secret answer")
                self.assertTrue(m1["ephemeral"])
                self.assertTrue(m2["ephemeral"])

                # Active RAM short-term buffer still works during session
                hist = mgr.get_conversation_history(sess["id"])
                self.assertEqual(len(hist), 2)

                # Closing session clears RAM buffer
                mgr.close_session_cleanup()
                self.assertEqual(mgr.get_conversation_history(sess["id"]), [])

                # Zero rows persisted in SQLite
                self.assertEqual(db.sessions.list_by_user("default"), [])
                self.assertEqual(db.messages.list_by_session(sess["id"]), [])

                # Turning Remember Chats OFF hides existing persisted DB sessions
                mgr.update_settings(remember_chats=True)
                persisted = mgr.create_session("Persisted Chat")
                self.assertEqual(len(mgr.list_sessions()), 1)

                mgr.update_settings(remember_chats=False)
                self.assertEqual(mgr.list_sessions(), [])
                eph = mgr.create_session("Ephemeral Chat")
                self.assertEqual(len(mgr.list_sessions()), 1)
                self.assertTrue(mgr.delete_session(eph["id"]))
                self.assertEqual(mgr.list_sessions(), [])
                self.assertTrue(mgr.delete_session(persisted["id"]))

    def test_selective_personal_and_long_term_gating_and_crud(self) -> None:
        cfg = load_config(user_path=None)
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "tael.db"
            with DatabaseManager(db_path) as db:
                mgr = MemoryManager(db, cfg)

                # Both personal and long-term are OFF by default -> never write
                self.assertIsNone(mgr.save_memory("personal", "My name is Siddardha"))
                self.assertIsNone(mgr.save_memory("long_term", "Uses Windows 11 8GB RAM"))
                extracted = mgr.extract_and_store_from_message(
                    "My name is Siddardha and I prefer concise Python code."
                )
                self.assertEqual(extracted, [])
                self.assertEqual(mgr.list_memories(), [])

                # Enable ONLY personal info
                mgr.update_settings(remember_personal_info=True)
                extracted2 = mgr.extract_and_store_from_message(
                    "My name is Siddardha and I prefer concise Python code."
                )
                self.assertEqual(len(extracted2), 1)
                self.assertEqual(extracted2[0]["category"], "personal")
                self.assertEqual(len(mgr.list_memories()), 1)

                # Enable long-term too, verify extraction + deduplication
                mgr.update_settings(remember_long_term=True)
                extracted3 = mgr.extract_and_store_from_message(
                    "My name is Siddardha and I prefer concise Python code."
                )
                self.assertEqual(len(extracted3), 2)
                self.assertEqual(len(mgr.list_memories()), 2)

                # Retrieve into AIEngine ContextBuilder
                engine = AIEngine(cfg)
                sess = mgr.create_session("Memory Chat")
                mgr.add_message(sess["id"], "user", "Hi TAEL")
                prepared = engine.prepare_prompt(
                    "Write a Python helper",
                    memory_manager=mgr,
                    session_id=sess["id"],
                )
                sys_content = prepared.context.messages[0]["content"]
                self.assertIn("Relevant user memories:", sys_content)
                self.assertIn("Python", sys_content)

                # Turning personal OFF immediately stops retrieving personal memories
                mgr.update_settings(remember_personal_info=False)
                retrieved = mgr.retrieve_relevant_memories("Siddardha Python")
                self.assertTrue(all("Siddardha" not in item for item in retrieved))

                # User control CRUD: update & delete
                all_mems = mgr.list_memories()
                target_id = all_mems[0]["id"]
                updated = mgr.update_memory(target_id, "Updated memory content")
                self.assertIsNotNone(updated)
                self.assertEqual(updated["content"], "Updated memory content")  # type: ignore[index]
                self.assertTrue(mgr.delete_memory(target_id))
                self.assertEqual(len(mgr.list_memories()), 1)


if __name__ == "__main__":
    unittest.main()
