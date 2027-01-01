"""Unit tests for TAEL v6.2 Milestone 3: Plain-Language Progress Narration."""

from __future__ import annotations

import json
from pathlib import Path
import sys
import unittest

REPO_ROOT = Path(__file__).resolve().parents[1]
TAEL_CORE_DIR = REPO_ROOT / "tael-core"
for _p in (REPO_ROOT, TAEL_CORE_DIR):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from ai.progress import PROGRESS_LABELS, format_progress_label, make_progress_event
from tael_core import (
    format_progress_label as core_format_progress_label,
    make_progress_event as core_make_progress_event,
)


class TestV62Milestone3Progress(unittest.TestCase):
    def test_public_exports(self) -> None:
        self.assertIs(core_format_progress_label, format_progress_label)
        self.assertIs(core_make_progress_event, make_progress_event)

    def test_all_builtin_phases_return_plain_language(self) -> None:
        expected = {
            "analyze_prompt": "Understanding your request…",
            "retrieve_memory": "Checking saved context…",
            "rag_search": "Searching your documents…",
            "rag_research": "Searching your documents…",
            "list_dir": "Inspecting workspace structure…",
            "search_code": "Searching project files…",
            "read_file": "Reading project files…",
            "explain_code": "Reading project files…",
            "write_file": "Preparing file changes…",
            "synthesize_response": "Writing summary…",
            "offline_notice": "Offline mode — answering from local knowledge.",
        }
        for phase, label in expected.items():
            self.assertEqual(format_progress_label(phase), label)
            self.assertNotIn("_", label)

        self.assertEqual(format_progress_label("completed", state="done"), "Completed.")
        self.assertEqual(format_progress_label("unknown_internal_tool"), "Working on your request…")

    def test_make_progress_event_schema(self) -> None:
        ev = make_progress_event(
            "agent",
            "search_code",
            state="running",
            detail="Searching workspace source files",
            run_id="run-123",
        )
        self.assertEqual(ev["type"], "progress_event")
        self.assertEqual(ev["scope"], "agent")
        self.assertEqual(ev["phase"], "search_code")
        self.assertEqual(ev["label"], PROGRESS_LABELS["search_code"])
        self.assertEqual(ev["state"], "running")
        self.assertEqual(ev["run_id"], "run-123")
        self.assertEqual(ev["detail"], "Searching workspace source files")
        self.assertIn("timestamp", ev)

    def test_ipc_contract_includes_progress_event(self) -> None:
        contract = json.loads((REPO_ROOT / "shared" / "ipc_contract.json").read_text(encoding="utf-8"))
        self.assertIn("progress_event", contract["events"])


if __name__ == "__main__":
    unittest.main()
