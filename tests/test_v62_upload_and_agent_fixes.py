"""Regression tests for live v6.2 testing bugs: document_ingest & Agent summary.txt."""

from __future__ import annotations

from pathlib import Path
import sys
import tempfile
import unittest

REPO_ROOT = Path(__file__).resolve().parents[1]
TAEL_CORE_DIR = REPO_ROOT / "tael-core"
TAEL_AGENT_DIR = REPO_ROOT / "tael-agent"
for _p in (REPO_ROOT, TAEL_CORE_DIR, TAEL_AGENT_DIR):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from ai.security.permission_gate import PermissionGate
from database.db_manager import DatabaseManager
from tael_agent.agent_loop import TaelAgent
from tael_agent.state import AgentState
from tael_core.configuration import load_config
from tael_core.router import CapabilityRouter


class TestV62LiveTestingFixes(unittest.TestCase):
    def test_document_ingest_risk_level_reconciled_from_legacy_medium(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with DatabaseManager(Path(tmp) / "legacy.db") as db:
                # Simulate legacy DB row where document_ingest was stuck as medium risk.
                db.tools_permissions.register_tool(
                    "document_ingest",
                    "Ingest and index a local document for RAG",
                    "medium",
                    enabled=True,
                )
                gate = PermissionGate(db)
                tools = {t["name"]: t for t in db.tools_permissions.list_tools()}
                self.assertEqual(tools["document_ingest"]["risk_level"], "low")
                # Should no longer fail with "medium risk requires confirmation".
                gate.require("document_ingest", scope=r"C:\Users\Test\Resume.pdf")

                # Verify user's explicit enabled=False preference is preserved during reconciliation.
                db.tools_permissions.register_tool(
                    "document_ingest",
                    "Old desc",
                    "medium",
                    enabled=False,
                )
                PermissionGate(db)
                tools_after = {t["name"]: t for t in db.tools_permissions.list_tools()}
                self.assertEqual(tools_after["document_ingest"]["risk_level"], "low")
                self.assertEqual(tools_after["document_ingest"]["enabled"], 0)

    def test_agent_summarize_directory_and_create_summary_txt(self) -> None:
        cfg = load_config(user_path=None)
        router = CapabilityRouter()
        goal = "summarize the project directory and also create summary.txt file"

        decision = router.route(goal, workspace="D:/Z_Temp")
        self.assertEqual(decision.mode, "agent_handoff")
        self.assertTrue(decision.needs_workspace)

        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp) / "Z_Temp"
            ws.mkdir()
            (ws / "notes.md").write_text("# Notes", encoding="utf-8")
            (ws / "subdir").mkdir()

            with DatabaseManager(Path(tmp) / "agent.db") as db:
                agent = TaelAgent(db, cfg)
                started = agent.start_plan(goal, workspace=str(ws))
                actions = [s["action"] for s in started["plan"]["steps"]]
                self.assertIn("list_dir", actions)
                self.assertIn("write_file", actions)

                res = agent.approve_plan(
                    started["run_id"],
                    prompt_callback=lambda _t, _s, _r: "allow_once",
                )
                self.assertEqual(res.state, AgentState.COMPLETED)

                out_file = ws / "summary.txt"
                self.assertTrue(out_file.is_file(), "summary.txt should be created in workspace")
                content = out_file.read_text(encoding="utf-8")
                self.assertIn("notes.md", content)
                self.assertIn("subdir", content)


if __name__ == "__main__":
    unittest.main()
