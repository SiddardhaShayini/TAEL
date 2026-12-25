"""Unit & integration tests for Phase 5: Hardware Awareness (psutil) & Graceful Degradation."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
import time
import unittest

from ai.engine import AIEngine
from ai.hardware import HardwareMonitor, evaluate_degradation
from config import load_config

PROJECT_ROOT = Path(__file__).resolve().parent.parent


class TestHardwareAwareness(unittest.TestCase):
    def test_simulated_pressure_degradation_ladder(self) -> None:
        cfg = load_config(user_path=None)

        # Normal (> 2560 MB free)
        normal = evaluate_degradation(3500.0, cfg)
        self.assertEqual(normal.tier, "normal")
        self.assertEqual(normal.max_context_length, 4096)
        self.assertEqual(normal.max_batch_size, 256)
        self.assertEqual(normal.max_threads, 4)
        self.assertFalse(normal.pause_rag_indexing)
        self.assertFalse(normal.abort_generation)
        self.assertIsNone(normal.warning_message)

        # Constrained (1536 - 2560 MB free) vs tighter constrained (1228 - 1536 MB free)
        constrained = evaluate_degradation(2000.0, cfg)
        self.assertEqual(constrained.tier, "constrained")
        self.assertEqual(constrained.max_context_length, 2048)
        self.assertEqual(constrained.max_batch_size, 128)
        self.assertEqual(constrained.max_tokens, 1024)
        self.assertFalse(constrained.pause_rag_indexing)
        self.assertFalse(constrained.abort_generation)
        self.assertIsNotNone(constrained.warning_message)

        tight_constrained = evaluate_degradation(1400.0, cfg)
        self.assertEqual(tight_constrained.tier, "constrained")
        self.assertEqual(tight_constrained.max_tokens, 768)

        # Critical (< 1228 MB free)
        critical = evaluate_degradation(1000.0, cfg)
        self.assertEqual(critical.tier, "critical")
        self.assertEqual(critical.max_threads, 2)
        self.assertTrue(critical.pause_rag_indexing)
        self.assertFalse(critical.abort_generation)
        self.assertIsNotNone(critical.warning_message)

        # Emergency (< 700 MB free)
        emergency = evaluate_degradation(500.0, cfg)
        self.assertEqual(emergency.tier, "emergency")
        self.assertTrue(emergency.pause_rag_indexing)
        self.assertTrue(emergency.abort_generation)
        self.assertTrue(emergency.unload_embeddings)
        self.assertIsNotNone(emergency.warning_message)

    def test_monitor_emergency_callback_and_ai_engine_caps(self) -> None:
        cfg = load_config(user_path=None)
        simulated_avail = [2000.0]
        emergencies: list[str] = []

        monitor = HardwareMonitor(
            cfg,
            sampler=lambda: (8192.0, simulated_avail[0], 2100.0, 18.0),
            on_emergency=lambda _snap, pol: emergencies.append(pol.tier),
        )
        engine = AIEngine(cfg, hardware_monitor=monitor)

        # Under constrained RAM, AIEngine automatically caps context_length to 2048 and batch_size to 128
        prepared = engine.prepare_prompt("Explain SQLite WAL mode")
        self.assertEqual(prepared.parameters.config.context_length, 2048)
        self.assertEqual(prepared.parameters.config.batch_size, 128)
        self.assertEqual(emergencies, [])

        # Drop RAM below 700 MB -> emergency callback fires immediately
        simulated_avail[0] = 550.0
        snap, policy = monitor.sample_once()
        self.assertEqual(snap.tier, "emergency")
        self.assertTrue(policy.abort_generation)
        self.assertEqual(emergencies, ["emergency"])

    def test_monitor_idle_cpu_overhead_under_one_percent(self) -> None:
        cfg = load_config(user_path=None)
        monitor = HardwareMonitor(cfg)

        t_cpu_start = time.process_time()
        t_wall_start = time.perf_counter()
        monitor.start()
        try:
            time.sleep(2.1)
        finally:
            monitor.stop()
        cpu_elapsed = time.process_time() - t_cpu_start
        wall_elapsed = time.perf_counter() - t_wall_start
        cpu_pct = (cpu_elapsed / wall_elapsed) * 100.0
        self.assertLess(cpu_pct, 1.0, f"Idle monitor CPU overhead too high: {cpu_pct:.3f}%")

    def test_worker_hardware_status_command(self) -> None:
        with subprocess.Popen(
            [sys.executable, "-u", "-m", "ai.providers.worker"],
            cwd=str(PROJECT_ROOT),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        ) as proc:
            assert proc.stdin is not None and proc.stdout is not None

            def _read_reply(expected_id: str) -> dict:
                while True:
                    line = proc.stdout.readline()
                    assert line, "Worker stdout closed unexpectedly"
                    msg = json.loads(line)
                    if msg.get("id") == expected_id:
                        return msg

            proc.stdin.write(json.dumps({"cmd": "hardware_status", "id": "hw1"}) + "\n")
            proc.stdin.flush()
            resp = _read_reply("hw1")
            self.assertEqual(resp["type"], "ok")
            self.assertIn(resp["policy"]["tier"], ("normal", "constrained", "critical", "emergency"))
            self.assertGreater(resp["snapshot"]["total_ram_mb"], 0.0)

            proc.stdin.write(json.dumps({"cmd": "shutdown", "id": "hw2"}) + "\n")
            proc.stdin.flush()
            _read_reply("hw2")
            self.assertEqual(proc.wait(timeout=5), 0)


if __name__ == "__main__":
    unittest.main()
