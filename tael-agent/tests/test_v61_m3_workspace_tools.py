"""Unit tests for TAEL v6.1 Milestone 3: Workspace Coding & Research Tools."""

from __future__ import annotations

import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest

TAEL_AGENT_DIR = Path(__file__).resolve().parents[1]
if str(TAEL_AGENT_DIR) not in sys.path:
    sys.path.insert(0, str(TAEL_AGENT_DIR))

from tael_agent import AgentState, PathGuard, TaelAgent, UnsafePathError
from tael_agent.tools import (
    tool_explain_code,
    tool_list_dir,
    tool_rag_research,
    tool_read_file,
    tool_search_code,
    tool_write_file,
)
from tael_core.database import DatabaseManager
from tael_core.engine import load_config


class TestV61Milestone3WorkspaceTools(unittest.TestCase):
    def test_workspace_tools_and_pathguard_enforcement(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp) / "workspace"
            ws.mkdir()
            (ws / "src").mkdir()
            (ws / "__pycache__").mkdir()
            (ws / "__pycache__" / "ignored.pyc").write_bytes(b"\x00\x01\x02")
            (ws / "src" / "app.py").write_text(
                "def greet(name: str) -> str:\n    return f'Hello {name}'\n\nclass Runner:\n    pass\n",
                encoding="utf-8",
            )
            outside = Path(tmp) / "outside.txt"
            outside.write_text("top secret", encoding="utf-8")

            guard = PathGuard([ws])
            get_guard = lambda: guard

            # list_dir
            listed = tool_list_dir({"path": ".", "recursive": True}, get_guard=get_guard)
            rel_paths = [e["relative_path"] for e in listed["entries"]]
            self.assertIn("src/app.py", rel_paths)
            self.assertFalse(any("__pycache__" in p for p in rel_paths))

            # read_file (sliced)
            read_res = tool_read_file(
                {"path": "src/app.py", "start_line": 1, "end_line": 2},
                get_guard=get_guard,
            )
            self.assertEqual(read_res["total_lines"], 5)
            self.assertIn("def greet", read_res["content"])
            self.assertNotIn("class Runner", read_res["content"])

            # search_code
            search_res = tool_search_code({"query": "Runner"}, get_guard=get_guard)
            self.assertEqual(search_res["count"], 1)
            self.assertEqual(search_res["matches"][0]["path"], "src/app.py")
            self.assertEqual(search_res["matches"][0]["line"], 4)

            # explain_code
            explain_res = tool_explain_code({"path": "src/app.py"}, get_guard=get_guard)
            self.assertIn("greet", explain_res["symbols"])
            self.assertIn("Runner", explain_res["symbols"])

            # write_file preview_only=True does not modify disk
            preview = tool_write_file(
                {"path": "src/new_mod.py", "content": "x = 1\n", "preview_only": True},
                get_guard=get_guard,
            )
            self.assertFalse(preview["applied"])
            self.assertIn("+x = 1", preview["diff"])
            self.assertFalse((ws / "src" / "new_mod.py").exists())

            # write_file preview_only=False writes file and returns diff
            written = tool_write_file(
                {"path": "src/new_mod.py", "content": "x = 1\n"},
                get_guard=get_guard,
            )
            self.assertTrue(written["applied"])
            self.assertEqual((ws / "src" / "new_mod.py").read_text(encoding="utf-8"), "x = 1\n")

            # PathGuard blocks traversal across every tool
            for fn, args in (
                (tool_read_file, {"path": "../outside.txt"}),
                (tool_write_file, {"path": "../outside.txt", "content": "hack"}),
                (tool_list_dir, {"path": ".."}),
                (tool_search_code, {"query": "secret", "path": ".."}),
                (tool_explain_code, {"path": "../outside.txt"}),
            ):
                with self.assertRaises(UnsafePathError):
                    fn(args, get_guard=get_guard)

    def test_rag_research_tool_citations(self) -> None:
        fake_rag = SimpleNamespace(
            search=lambda query, top_k=4, document_id=None: [
                SimpleNamespace(
                    document_id="doc-1",
                    filename="architecture.md",
                    page_number=2,
                    score=0.91234,
                    content="TAEL uses SQLite WAL + sqlite-vec.",
                )
            ]
        )
        captured = []
        res = tool_rag_research(
            {"query": "SQLite architecture", "top_k": 3},
            rag_pipeline=fake_rag,  # type: ignore[arg-type]
            on_rag_refs=lambda refs: captured.extend(refs),
        )
        self.assertEqual(res["count"], 1)
        self.assertEqual(res["citations"][0]["filename"], "architecture.md")
        self.assertEqual(len(captured), 1)

    def test_agent_builtin_tools_sequential_execution(self) -> None:
        cfg = load_config(user_path=None)
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp) / "workspace"
            ws.mkdir()
            (ws / "hello.py").write_text("def hello():\n    return 'world'\n", encoding="utf-8")

            with DatabaseManager(Path(tmp) / "tael_v61_m3.db") as db:
                agent = TaelAgent(db, cfg)
                tool_names = {m["name"] for m in agent.list_tools()}
                for expected in (
                    "read_file",
                    "write_file",
                    "list_dir",
                    "search_code",
                    "explain_code",
                    "rag_research",
                ):
                    self.assertIn(expected, tool_names)

                plan_json = json.dumps(
                    {
                        "goal": "Read and update hello.py",
                        "steps": [
                            {
                                "id": 1,
                                "tool": "read_file",
                                "reason": "Read hello.py",
                                "args": {"path": "hello.py"},
                            },
                            {
                                "id": 2,
                                "tool": "write_file",
                                "reason": "Add goodbye.py",
                                "args": {"path": "goodbye.py", "content": "def bye():\n    return 'bye'\n"},
                            },
                        ],
                    }
                )
                status = agent.start_plan(
                    "Read and update hello.py",
                    workspace=str(ws),
                    llm_plan_fn=lambda _g: plan_json,
                )
                res = agent.approve_plan(status["run_id"], interactive_permissions=True)
                # file_read prompts first when interactive_permissions=True
                self.assertEqual(res.state, AgentState.WAITING_PERMISSION)
                self.assertEqual(res.context.pending_permission["tool_name"], "read_file")  # type: ignore[index]

                res2 = agent.resolve_permission(status["run_id"], "allow_session")
                # file_write prompts next
                self.assertEqual(res2.state, AgentState.WAITING_PERMISSION)
                self.assertEqual(res2.context.pending_permission["tool_name"], "write_file")  # type: ignore[index]

                final_res = agent.resolve_permission(status["run_id"], "allow_once")
                self.assertEqual(final_res.state, AgentState.COMPLETED)
                self.assertTrue((ws / "goodbye.py").is_file())
