"""Tests for TAEL v6.2 Milestone 2: SQLite Agent Run Persistence & Recovery."""

from __future__ import annotations

import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest

REPO_ROOT = Path(__file__).resolve().parents[2]
TAEL_CORE_DIR = REPO_ROOT / "tael-core"
TAEL_AGENT_DIR = REPO_ROOT / "tael-agent"
for _p in (REPO_ROOT, TAEL_CORE_DIR, TAEL_AGENT_DIR):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from database.connection import close_connection, open_connection
from database.db_manager import DatabaseManager
from database.migrations import apply_migrations, discover_migrations
from tael_agent.agent_loop import TaelAgent
from tael_agent.state import AgentState
from tael_core.configuration import load_config


class TestV62Milestone2Persistence(unittest.TestCase):
    def test_migration_006_and_timestamped_backup_from_v5(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "tael.db"
            conn = open_connection(db_path, load_vec=True)
            try:
                # Apply only migrations 1..5 to simulate an existing v6.1 database.
                for version, sql_path in discover_migrations():
                    if version <= 5:
                        conn.executescript(sql_path.read_text(encoding="utf-8"))
                        conn.execute(f"PRAGMA user_version = {version};")
                conn.execute(
                    "INSERT INTO users (id, display_name, created_at) VALUES ('u1', 'Owner', '2026-01-01T00:00:00Z')"
                )
                conn.commit()
            finally:
                close_connection(conn)

            with DatabaseManager(db_path) as db:
                self.assertEqual(db.current_version(), 6)
                row = db.conn.execute("SELECT display_name FROM users WHERE id = 'u1'").fetchone()
                self.assertEqual(row[0], "Owner")
                # Re-running migrations is idempotent.
                self.assertEqual(apply_migrations(db.conn), 6)

            versioned_baks = list(Path(tmp).glob("tael.db.bak.v5.*"))
            self.assertEqual(len(versioned_baks), 1, f"Expected timestamped v5 backup, found {versioned_baks}")
            self.assertTrue((Path(tmp) / "tael.db.bak").is_file())

    def test_crash_restart_hydrates_and_resumes_paused_run(self) -> None:
        cfg = load_config(user_path=None)
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "tael_restart.db"
            ws = Path(tmp) / "workspace"
            ws.mkdir()
            (ws / "hello.txt").write_text("hello world", encoding="utf-8")

            with DatabaseManager(db_path) as db:
                agent1 = TaelAgent(db, cfg)
                started = agent1.start_plan(
                    "Explore files in workspace",
                    workspace=str(ws),
                    session_id="sess-restart",
                )
                run_id = started["run_id"]
                self.assertEqual(started["state"], AgentState.WAITING_APPROVAL.value)

                # Simulate pause mid-execution (Running -> Paused) before app restart.
                agent1._runs[run_id].context.state_machine.transition_to(
                    AgentState.RUNNING, "User approved plan"
                )
                paused = agent1.pause_run(run_id)
                self.assertEqual(paused["state"], AgentState.PAUSED.value)

            # Brand-new TaelAgent instance (empty in-memory _runs) hydrates from SQLite.
            with DatabaseManager(db_path) as db:
                agent2 = TaelAgent(db, cfg)
                listed = agent2.list_persisted_runs()
                self.assertEqual(len(listed), 1)
                self.assertEqual(listed[0]["id"], run_id)
                self.assertEqual(listed[0]["state"], AgentState.PAUSED.value)

                resumed = agent2.resume_run(
                    run_id,
                    prompt_callback=lambda _t, _s, _r: "allow_once",
                )
                self.assertEqual(resumed.state, AgentState.COMPLETED)

                persisted = agent2.get_persisted_run(run_id)
                self.assertIsNotNone(persisted)
                assert persisted is not None
                self.assertEqual(persisted["state"], AgentState.COMPLETED.value)
                self.assertTrue(len(persisted["steps"]) >= 1)
                self.assertTrue(all(s["status"] == "completed" for s in persisted["steps"]))

                # Add artifact and confirm delete cascades.
                db.agent_runs.add_artifact(
                    run_id,
                    kind="summary",
                    title="Run Summary",
                    content_or_path="Completed workspace inspection.",
                )
                with_art = agent2.get_persisted_run(run_id)
                assert with_art is not None
                self.assertEqual(len(with_art["artifacts"]), 1)

                self.assertTrue(agent2.delete_persisted_run(run_id))
                self.assertIsNone(agent2.get_persisted_run(run_id))

    def test_redaction_and_corrupt_plan_tolerance(self) -> None:
        cfg = load_config(user_path=None)
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "tael_redact.db"
            with DatabaseManager(db_path) as db:
                agent = TaelAgent(db, cfg)
                db.agent_runs.upsert_run(
                    "corrupt-run",
                    goal="Test corrupt JSON",
                    state=AgentState.PAUSED.value,
                    plan_json="{not-valid-json",
                )
                self.assertIsNone(agent._hydrate_run("corrupt-run"))

                started = agent.start_plan("Simple goal")
                run_id = started["run_id"]
                agent._persist_step(
                    run_id,
                    agent._runs[run_id].plan.steps[0],
                    result_summary="Using api_key=sk-supersecret123 and token: abc999",
                )
                fetched = agent.get_persisted_run(run_id)
                assert fetched is not None
                summary = fetched["steps"][0]["result_summary"]
                self.assertNotIn("sk-supersecret123", summary)
                self.assertNotIn("abc999", summary)
                self.assertIn("[REDACTED]", summary)

    def test_ipc_contract_includes_m2_commands(self) -> None:
        contract = json.loads((REPO_ROOT / "shared" / "ipc_contract.json").read_text(encoding="utf-8"))
        cmds = set(contract["commands"])
        for expected in ("agent_list_runs", "agent_get_run", "agent_delete_run"):
            self.assertIn(expected, cmds)


if __name__ == "__main__":
    unittest.main()
