"""Phase 9 release verification tests: offline operation, startup/exit latency, and clean process teardown."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest

import psutil

from ai.logging_config import setup_logging
from config import load_config
from database import DatabaseManager

PROJECT_ROOT = Path(__file__).resolve().parent.parent


class TestPhase9ReleaseReadiness(unittest.TestCase):
    def test_first_run_offline_initialization_and_logging(self) -> None:
        from loguru import logger

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            cfg = load_config(user_path=None)
            cfg["logging"]["console"] = False
            try:
                log_path = setup_logging(cfg, logs_dir=tmp_path / "logs")
                self.assertTrue(log_path.parent.is_dir())

                with DatabaseManager(tmp_path / "database" / "tael.db") as db:
                    self.assertGreaterEqual(db.current_version(), 2)
                    user = db.users.ensure_default_user()
                    self.assertEqual(user["id"], "default")
            finally:
                logger.remove()

    def test_worker_startup_latency_and_zero_residual_processes(self) -> None:
        t0 = time.perf_counter()
        with subprocess.Popen(
            [sys.executable, "-u", "-m", "ai.providers.worker"],
            cwd=str(PROJECT_ROOT),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        ) as proc:
            pid = proc.pid
            assert proc.stdin is not None and proc.stdout is not None

            def _read_reply(expected_id: str) -> dict:
                while True:
                    line = proc.stdout.readline()
                    assert line, "Worker stdout closed unexpectedly"
                    msg = json.loads(line)
                    if msg.get("id") == expected_id:
                        return msg

            proc.stdin.write(json.dumps({"cmd": "health", "id": "p9-1"}) + "\n")
            proc.stdin.flush()
            resp = _read_reply("p9-1")
            startup_secs = time.perf_counter() - t0
            self.assertEqual(resp["type"], "ok")
            self.assertLess(startup_secs, 5.0, f"Worker cold startup too slow: {startup_secs:.2f}s")

            proc.stdin.write(json.dumps({"cmd": "shutdown", "id": "p9-2"}) + "\n")
            proc.stdin.flush()
            _read_reply("p9-2")
            rc = proc.wait(timeout=5)
            self.assertEqual(rc, 0)

        self.assertFalse(psutil.pid_exists(pid), "Worker process remained alive after shutdown")


if __name__ == "__main__":
    unittest.main()
