"""Unit & integration tests for Phase 3: IModelProvider, LlamaCppProvider, registry, and worker."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from ai.models.registry import infer_quantization, sync_local_models
from ai.providers import GenerationConfig, IModelProvider, LlamaCppProvider, ModelProviderError
from config import load_config
from database import DatabaseManager

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_GGUF = PROJECT_ROOT / "ai" / "models" / "Ministral-3-3B-Instruct-2512-Q4_K_M.gguf"


class TestModelProvider(unittest.TestCase):
    def test_interface_contract_and_missing_model_error(self) -> None:
        provider = LlamaCppProvider()
        self.assertIsInstance(provider, IModelProvider)
        self.assertFalse(provider.health()["loaded"])

        with self.assertRaises(ModelProviderError):
            provider.load("ai/models/does-not-exist.gguf", {})

        with self.assertRaises(ModelProviderError):
            provider.generate("hello", GenerationConfig())

    def test_model_registry_sync_and_swap_metadata(self) -> None:
        self.assertEqual(infer_quantization("Ministral-3-3B-Instruct-2512-Q4_K_M.gguf"), "Q4_K_M")
        self.assertEqual(infer_quantization("qwen2.5-3b-instruct-q5_k_m.gguf"), "Q5_K_M")

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            models_dir = tmp_path / "models"
            models_dir.mkdir()
            (models_dir / "Ministral-3-3B-Instruct-2512-Q4_K_M.gguf").write_bytes(b"mock1")
            (models_dir / "Qwen2.5-3B-Instruct-Q4_K_M.gguf").write_bytes(b"mock2")

            cfg = load_config(user_path=None)
            cfg["paths"]["models_dir"] = str(models_dir)
            cfg["model"]["default_file"] = str(models_dir / "Ministral-3-3B-Instruct-2512-Q4_K_M.gguf")

            with DatabaseManager(tmp_path / "tael.db") as db:
                models = sync_local_models(db, cfg)
                self.assertEqual(len(models), 2)
                default_m = db.models.get_default()
                self.assertIsNotNone(default_m)
                self.assertEqual(default_m["id"], cfg["model"]["default_id"])  # type: ignore[index]

    def test_worker_health_and_clean_shutdown(self) -> None:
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

            proc.stdin.write(json.dumps({"cmd": "health", "id": "1"}) + "\n")
            proc.stdin.flush()
            health_line = _read_reply("1")
            self.assertEqual(health_line["type"], "ok")
            self.assertFalse(health_line["health"]["loaded"])

            proc.stdin.write(json.dumps({"cmd": "shutdown", "id": "2"}) + "\n")
            proc.stdin.flush()
            shutdown_line = _read_reply("2")
            self.assertEqual(shutdown_line["type"], "ok")
            self.assertTrue(shutdown_line["shutdown"])

            rc = proc.wait(timeout=5)
            self.assertEqual(rc, 0)

    def test_live_ministral_load_stream_cancel_and_unload(self) -> None:
        if not DEFAULT_GGUF.is_file():
            self.skipTest(f"Default GGUF not found at {DEFAULT_GGUF}")

        provider = LlamaCppProvider()
        try:
            # Use bounded test context/threads for fast CI-friendly verification on CPU.
            loaded = provider.load(
                str(DEFAULT_GGUF),
                {"context_length": 512, "threads": 2, "batch_size": 128},
            )
            self.assertTrue(loaded)
            health = provider.health()
            self.assertTrue(health["loaded"])
            self.assertLessEqual(health["rss_mb"], 3500.0)

            # Stream a short completion asynchronously
            async def _collect_stream() -> list[str]:
                tokens: list[str] = []
                async for tok in provider.stream(
                    "Reply with one word: Hello",
                    GenerationConfig(temperature=0.1, max_tokens=12, context_length=512, threads=2),
                ):
                    tokens.append(tok)
                return tokens

            tokens = asyncio.run(_collect_stream())
            self.assertGreater(len(tokens), 0)
            stats = provider.statistics()
            self.assertGreater(stats["tokens_generated"], 0)
            self.assertGreater(stats["tokens_per_second"], 0.0)

            # Test immediate cancel mid-stream
            cancelled_tokens: list[str] = []
            for tok in provider.iter_tokens(
                "Count slowly from 1 to 100:",
                GenerationConfig(temperature=0.1, max_tokens=64, context_length=512, threads=2),
            ):
                cancelled_tokens.append(tok)
                if len(cancelled_tokens) >= 2:
                    provider.cancel()
            self.assertLessEqual(len(cancelled_tokens), 3)
            self.assertTrue(provider.statistics()["cancelled"])
        finally:
            provider.unload()
            self.assertFalse(provider.health()["loaded"])


if __name__ == "__main__":
    unittest.main()
