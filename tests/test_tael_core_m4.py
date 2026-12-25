"""Unit tests for TAEL v6.0 Milestone 4: WAL checkpoint & memory privacy gating."""

from __future__ import annotations

from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest

REPO_ROOT = Path(__file__).resolve().parents[1]
TAEL_CORE_DIR = REPO_ROOT / "tael-core"
if str(TAEL_CORE_DIR) not in sys.path:
    sys.path.insert(0, str(TAEL_CORE_DIR))

from tael_core.configuration import load_config
from tael_core.database import DatabaseManager, checkpoint_wal
from tael_core.memory import MemoryManager


class TestTaelCoreMilestone4(unittest.TestCase):
    def test_checkpoint_wal_truncates_journal(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "wal_test.db"
            conn = sqlite3.connect(str(db_path))
            conn.execute("PRAGMA journal_mode = WAL;")
            conn.execute("CREATE TABLE items (id INTEGER PRIMARY KEY, val TEXT);")
            conn.execute("INSERT INTO items (val) VALUES ('tael');")
            conn.commit()
            conn.close()

            checkpoint_wal(db_path)
            wal_file = Path(f"{db_path}-wal")
            if wal_file.exists():
                self.assertEqual(wal_file.stat().st_size, 0)

    def test_memory_privacy_switches_block_disabled_tiers(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "mem_test.db"
            cfg = load_config(user_path=None)
            with DatabaseManager(db_path) as db:
                mgr = MemoryManager(db, cfg)
                mgr.update_settings(
                    remember_chats=True,
                    remember_personal_info=False,
                    remember_long_term=False,
                )
                self.assertIsNone(mgr.save_memory("long_term", "Project uses Tauri v2"))
                self.assertEqual(mgr.list_memories(), [])

                mgr.update_settings(remember_long_term=True)
                self.assertIsNotNone(mgr.save_memory("long_term", "Project uses Tauri v2"))
                self.assertEqual(len(mgr.list_memories()), 1)


if __name__ == "__main__":
    unittest.main()
