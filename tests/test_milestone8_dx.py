"""Unit & integration tests for Milestone 8: Offline Checksum Verifier, DX Scripts & CI."""

from __future__ import annotations

import hashlib
from pathlib import Path
import tempfile
import unittest

from ai.models.verifier import verify_file_sha256
from ai.security import UnsafePathError
from config.config_loader import PROJECT_ROOT


class TestMilestone8Dx(unittest.TestCase):
    def test_verify_file_sha256_match_mismatch_and_missing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            sample = Path(tmp) / "sample.bin"
            payload = b"tael-ai-v5-offline-checksum-test"
            sample.write_bytes(payload)
            expected = hashlib.sha256(payload).hexdigest()

            res_ok = verify_file_sha256(sample, expected_sha256=expected.upper())
            self.assertTrue(res_ok["matched"])
            self.assertEqual(res_ok["sha256"], expected)

            res_bad = verify_file_sha256(sample, expected_sha256="0" * 64)
            self.assertFalse(res_bad["matched"])

            with self.assertRaises(UnsafePathError):
                verify_file_sha256(Path(tmp) / "missing.bin")

    def test_dx_scripts_and_ci_workflow_present(self) -> None:
        test_all = PROJECT_ROOT / "tools" / "test_all.ps1"
        dev_ps1 = PROJECT_ROOT / "tools" / "dev.ps1"
        ci_yml = PROJECT_ROOT / ".github" / "workflows" / "ci.yml"

        self.assertTrue(test_all.is_file())
        self.assertTrue(dev_ps1.is_file())
        self.assertTrue(ci_yml.is_file())
        self.assertIn("CARGO_BUILD_JOBS", test_all.read_text(encoding="utf-8"))
        self.assertIn("pull_request:", ci_yml.read_text(encoding="utf-8"))
