"""Unit tests for TAEL v6.1 Milestone 2: Security, Workspace & Audit."""

from __future__ import annotations

import json
from pathlib import Path
import sys
import tempfile
import unittest

TAEL_AGENT_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = TAEL_AGENT_DIR.parent
if str(TAEL_AGENT_DIR) not in sys.path:
    sys.path.insert(0, str(TAEL_AGENT_DIR))

from tael_agent import (
    AUDIT_AGENT_CANCELLED,
    AUDIT_PERMISSION_DENIED,
    AUDIT_PERMISSION_GRANTED,
    AUDIT_PERMISSION_REQUESTED,
    AUDIT_PLANNING_STARTED,
    AUDIT_PLAN_APPROVED,
    AUDIT_SUMMARY_GENERATED,
    AUDIT_TOOL_FINISHED,
    AUDIT_TOOL_STARTED,
    AgentState,
    PathGuard,
    TaelAgent,
    ToolManifest,
    UnsafePathError,
    WorkspaceSession,
    export_audit_log,
)
from tael_core.contracts import load_ipc_contract
from tael_core.database import DatabaseManager
from tael_core.engine import load_config


class TestV61Milestone2SecurityAudit(unittest.TestCase):
    def test_path_guard_enforces_workspace_and_rejects_traversal_and_unc(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp) / "project"
            ws.mkdir()
            (ws / "src").mkdir()
            target_file = ws / "src" / "main.py"
            target_file.write_text("print('ok')\n", encoding="utf-8")

            outside = Path(tmp) / "secret.txt"
            outside.write_text("secret", encoding="utf-8")

            session = WorkspaceSession.from_path(ws)
            resolved = session.resolve_path("src/main.py", must_exist=True, must_be_file=True)
            self.assertEqual(resolved, target_file.resolve())

            with self.assertRaises(UnsafePathError):
                session.resolve_path("../secret.txt")
            with self.assertRaises(UnsafePathError):
                session.resolve_path(outside)
            with self.assertRaises(UnsafePathError):
                session.resolve_path("\\\\server\\share\\file.txt")
            with self.assertRaises(UnsafePathError):
                session.resolve_path("\\\\.\\C:\\Windows\\System32")
            with self.assertRaises(UnsafePathError):
                PathGuard([ws / "does_not_exist"])

    def test_interactive_permission_allow_once_allow_session_and_deny(self) -> None:
        cfg = load_config(user_path=None)
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp) / "workspace"
            ws.mkdir()
            with DatabaseManager(Path(tmp) / "tael_v61_m2.db") as db:
                perm_requests = []
                agent = TaelAgent(
                    db,
                    cfg,
                    on_permission_request=lambda req: perm_requests.append(req),
                )
                agent.tools.register_manifest(
                    ToolManifest(
                        name="list_dir",
                        category="filesystem",
                        description="List workspace files",
                        permission="file_read",
                        risk_level="medium",
                        requires_workspace=True,
                    ),
                    handler=lambda _a: ["README.md"],
                )

                # 1. Interactive pause -> allow_once -> Completed
                status = agent.start_plan("Explore files", workspace=str(ws), session_id="sess-1")
                res1 = agent.approve_plan(status["run_id"], interactive_permissions=True)
                self.assertEqual(res1.state, AgentState.WAITING_PERMISSION)
                self.assertEqual(len(perm_requests), 1)
                self.assertEqual(perm_requests[0]["tool_name"], "list_dir")

                res1_done = agent.resolve_permission(status["run_id"], "allow_once")
                self.assertEqual(res1_done.state, AgentState.COMPLETED)

                # 2. allow_session caches permission for the same session_id
                status2 = agent.start_plan("Explore files again", workspace=str(ws), session_id="sess-1")
                res2 = agent.approve_plan(status2["run_id"], interactive_permissions=True)
                self.assertEqual(res2.state, AgentState.WAITING_PERMISSION)
                res2_done = agent.resolve_permission(status2["run_id"], "allow_session")
                self.assertEqual(res2_done.state, AgentState.COMPLETED)

                status3 = agent.start_plan("Explore files third time", workspace=str(ws), session_id="sess-1")
                res3 = agent.approve_plan(status3["run_id"], interactive_permissions=True)
                self.assertEqual(res3.state, AgentState.COMPLETED)

                # 3. deny halts immediately in a different session
                status4 = agent.start_plan("Explore files denied", workspace=str(ws), session_id="sess-2")
                res4 = agent.approve_plan(status4["run_id"], interactive_permissions=True)
                self.assertEqual(res4.state, AgentState.WAITING_PERMISSION)
                res4_denied = agent.resolve_permission(status4["run_id"], "deny")
                self.assertEqual(res4_denied.state, AgentState.FAILED)

                # Verify comprehensive audit_log entries & export formats
                actions = {row["action"] for row in db.audit_log.list_recent(limit=100)}
                for expected in (
                    AUDIT_PLANNING_STARTED,
                    AUDIT_PLAN_APPROVED,
                    AUDIT_PERMISSION_REQUESTED,
                    AUDIT_PERMISSION_GRANTED,
                    AUDIT_PERMISSION_DENIED,
                    AUDIT_TOOL_STARTED,
                    AUDIT_TOOL_FINISHED,
                    AUDIT_SUMMARY_GENERATED,
                ):
                    self.assertIn(expected, actions)

                # Cancel event also audited
                status5 = agent.start_plan("Cancel me", workspace=str(ws))
                agent.cancel_run(status5["run_id"])
                actions_after_cancel = {row["action"] for row in db.audit_log.list_recent(limit=100)}
                self.assertIn(AUDIT_AGENT_CANCELLED, actions_after_cancel)

                exported_json = json.loads(export_audit_log(db, fmt="json", limit=50))
                self.assertGreater(exported_json["count"], 0)
                exported_csv = export_audit_log(db, fmt="csv", limit=50)
                self.assertIn("action,tool_name,scope,decision", exported_csv)
                exported_md = export_audit_log(db, fmt="markdown", limit=50)
                self.assertIn("# TAEL Audit Log Export", exported_md)

    def test_offline_mode_hard_blocks_network_tools(self) -> None:
        cfg = load_config(user_path=None)
        with tempfile.TemporaryDirectory() as tmp:
            with DatabaseManager(Path(tmp) / "tael_v61_offline.db") as db:
                agent = TaelAgent(db, cfg)
                agent.tools.register_manifest(
                    ToolManifest(
                        name="web_fetch",
                        category="network",
                        description="Fetch URL",
                        permission="internet",
                        risk_level="high",
                        requires_workspace=False,
                    ),
                    handler=lambda _a: "should not run",
                )
                status = agent.start_plan(
                    "Fetch docs",
                    llm_plan_fn=lambda _g: json.dumps(
                        {
                            "goal": "Fetch docs",
                            "steps": [
                                {"id": 1, "tool": "web_fetch", "reason": "Fetch", "status": "pending"}
                            ],
                        }
                    ),
                )
                res = agent.approve_plan(status["run_id"])
                self.assertEqual(res.state, AgentState.FAILED)
                self.assertIn("Offline Mode is ON", res.error or "")

    def test_ipc_contract_includes_m2_commands(self) -> None:
        contract = load_ipc_contract(REPO_ROOT / "shared" / "ipc_contract.json")
        self.assertIn("agent_permission_respond", contract["commands"])
        self.assertIn("audit_export", contract["commands"])
