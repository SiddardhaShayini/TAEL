"""Unit & integration tests for Milestone 7: Security Hardening, PermissionGate & Audit Log."""

from __future__ import annotations

from pathlib import Path
import sys
import tempfile
import unittest

REPO_ROOT = Path(__file__).resolve().parents[1]
TAEL_CORE_DIR = REPO_ROOT / "tael-core"
if str(TAEL_CORE_DIR) not in sys.path:
    sys.path.insert(0, str(TAEL_CORE_DIR))

from ai.security import (
    PermissionDeniedError,
    PermissionGate,
    UnsafePathError,
    validate_safe_local_path,
)
from database import DatabaseManager


class TestMilestone7Security(unittest.TestCase):
    def test_permission_gate_audit_log_and_deny_enforcement(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with DatabaseManager(Path(tmp) / "tael.db") as db:
                self.assertGreaterEqual(db.schema_version, 4)
                gate = PermissionGate(db)

                # Low risk auto-allows and logs
                self.assertTrue(gate.check("diagnostics_export"))

                # Critical risk denies without explicit callback
                self.assertFalse(gate.check("wipe_all_data"))
                with self.assertRaises(PermissionDeniedError):
                    gate.require("wipe_all_data")

                # Callback returning allow_once succeeds
                self.assertTrue(
                    gate.check("wipe_all_data", prompt_callback=lambda *_: "allow_once")
                )

                # Explicit deny persists and blocks
                gate.set_decision("document_ingest", "*", "deny")
                with self.assertRaises(PermissionDeniedError):
                    gate.require("document_ingest", scope="/tmp/secret.pdf")

                logs = db.audit_log.list_recent(limit=20)
                self.assertGreaterEqual(len(logs), 4)

    def test_path_guard_and_tael_core_security_exports(self) -> None:
        from tael_core import security

        self.assertTrue(hasattr(security, "PermissionGate"))
        self.assertTrue(hasattr(security, "validate_safe_local_path"))

        with self.assertRaises(UnsafePathError):
            validate_safe_local_path("")
        with self.assertRaises(UnsafePathError):
            validate_safe_local_path("bad\x00path.txt")
        with self.assertRaises(UnsafePathError):
            validate_safe_local_path(r"\\.\PhysicalDrive0")

        with tempfile.TemporaryDirectory() as tmp:
            good = Path(tmp) / "note.txt"
            good.write_text("ok", encoding="utf-8")
            resolved = validate_safe_local_path(good)
            self.assertEqual(resolved, good.resolve())
