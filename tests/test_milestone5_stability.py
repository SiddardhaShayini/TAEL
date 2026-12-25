"""Unit & integration tests for Milestone 5: Worker Stability, Error Envelopes & Resource Budgeting."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from ai.diagnostics import export_diagnostics_bundle
from ai.errors import build_error_envelope
from ai.hardware import HardwareMonitor, ResourceBudgeter
from config import load_config
from config.config_loader import PROJECT_ROOT


class TestMilestone5Stability(unittest.TestCase):
    def test_resource_budgeter_model_and_rag_checks(self) -> None:
        cfg = load_config(user_path=None)
        with tempfile.TemporaryDirectory() as tmp:
            fake_gguf = Path(tmp) / "tiny.gguf"
            fake_gguf.write_bytes(b"GGUF" * 1024)  # ~4 KB

            # 1. Sufficient RAM -> allowed
            mon_ok = HardwareMonitor(
                cfg,
                sampler=lambda: (8192.0, 4096.0, 150.0, 10.0),
            )
            budgeter_ok = ResourceBudgeter(mon_ok, cfg)
            res_ok = budgeter_ok.check_model_load(fake_gguf)
            self.assertTrue(res_ok.allowed)
            self.assertGreater(res_ok.required_mb, 0.0)

            # 2. Missing file -> TAEL_ERR_MODEL_NOT_FOUND
            res_missing = budgeter_ok.check_model_load(Path(tmp) / "missing.gguf")
            self.assertFalse(res_missing.allowed)
            self.assertEqual(res_missing.error_code, "TAEL_ERR_MODEL_NOT_FOUND")

            # 3. Emergency RAM pressure -> TAEL_ERR_RAM_PRESSURE & TAEL_ERR_RAG_PAUSED
            mon_low = HardwareMonitor(
                cfg,
                sampler=lambda: (8192.0, 200.0, 3500.0, 85.0),
            )
            budgeter_low = ResourceBudgeter(mon_low, cfg)
            res_low = budgeter_low.check_model_load(fake_gguf)
            self.assertFalse(res_low.allowed)
            self.assertEqual(res_low.error_code, "TAEL_ERR_RAM_PRESSURE")

            res_rag = budgeter_low.check_rag_ingest(fake_gguf)
            self.assertFalse(res_rag.allowed)
            self.assertEqual(res_rag.error_code, "TAEL_ERR_RAG_PAUSED")

    def test_error_envelope_and_redacted_diagnostics_export(self) -> None:
        env = build_error_envelope("TAEL_ERR_RAM_PRESSURE", detail="Only 300 MB free")
        self.assertEqual(env.code, "TAEL_ERR_RAM_PRESSURE")
        self.assertTrue(env.recoverable)
        self.assertEqual(env.detail, "Only 300 MB free")

        cfg = load_config(user_path=None)
        mon = HardwareMonitor(cfg, sampler=lambda: (8192.0, 4096.0, 180.0, 5.0))
        with tempfile.TemporaryDirectory() as tmp:
            out_path = export_diagnostics_bundle(Path(tmp), cfg, mon)
            self.assertTrue(out_path.is_file())
            data = json.loads(out_path.read_text(encoding="utf-8"))
            self.assertTrue(data["redacted"])
            self.assertIn("hardware", data)
            self.assertIn("platform", data)

    def test_worker_diagnostics_export_roundtrip(self) -> None:
        with subprocess.Popen(
            [sys.executable, "-u", "-m", "ai.providers.worker"],
            cwd=str(PROJECT_ROOT),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        ) as proc:
            assert proc.stdin is not None and proc.stdout is not None
            proc.stdin.write(json.dumps({"cmd": "diagnostics_export", "id": "d1"}) + "\n")
            proc.stdin.flush()

            diag_resp = None
            for _ in range(10):
                line = proc.stdout.readline().strip()
                if not line:
                    continue
                msg = json.loads(line)
                if msg.get("id") == "d1":
                    diag_resp = msg
                    break

            proc.stdin.write(json.dumps({"cmd": "shutdown", "id": "s1"}) + "\n")
            proc.stdin.flush()
            proc.wait(timeout=5)

            self.assertIsNotNone(diag_resp)
            assert diag_resp is not None
            self.assertEqual(diag_resp["type"], "ok")
            diag_file = Path(diag_resp["path"])
            self.assertTrue(diag_file.is_file())
            diag_file.unlink(missing_ok=True)
