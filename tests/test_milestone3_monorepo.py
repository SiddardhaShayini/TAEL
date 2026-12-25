"""Unit & integration tests for Milestone 3: Core Monorepo Extraction & Shared Contracts."""

from __future__ import annotations

from pathlib import Path
import sys
import unittest

REPO_ROOT = Path(__file__).resolve().parents[1]
TAEL_CORE_DIR = REPO_ROOT / "tael-core"
if str(TAEL_CORE_DIR) not in sys.path:
    sys.path.insert(0, str(TAEL_CORE_DIR))

from tools.lint_boundaries import check_core_import_boundaries, check_shared_contracts


class TestMilestone3Monorepo(unittest.TestCase):
    def test_tael_core_exports_and_shared_contracts(self) -> None:
        import tael_core
        from tael_core import contracts, database, engine, errors, hardware, memory, rag, runtime

        self.assertEqual(tael_core.CORE_API_VERSION, "1.0.0")
        self.assertTrue(hasattr(runtime, "LlamaCppProvider"))
        self.assertTrue(hasattr(database, "DatabaseManager"))
        self.assertTrue(hasattr(hardware, "HardwareMonitor"))
        self.assertTrue(hasattr(memory, "MemoryManager"))
        self.assertTrue(hasattr(rag, "RagPipeline"))
        self.assertTrue(hasattr(engine, "AIEngine"))

        ipc = contracts.load_ipc_contract()
        self.assertIn("stream", ipc["commands"])
        self.assertIn("token", ipc["events"])

        env = errors.build_error_envelope("TAEL_ERR_MODEL_NOT_FOUND", detail="missing.gguf")
        self.assertEqual(env.code, "TAEL_ERR_MODEL_NOT_FOUND")
        self.assertTrue(env.recoverable)
        self.assertEqual(env.detail, "missing.gguf")

    def test_boundary_and_contract_linter_passes(self) -> None:
        self.assertEqual(check_core_import_boundaries(REPO_ROOT), [])
        self.assertEqual(check_shared_contracts(REPO_ROOT), [])

    def test_tael_agent_placeholder_exists(self) -> None:
        self.assertTrue((REPO_ROOT / "tael-agent" / "README.md").is_file())
