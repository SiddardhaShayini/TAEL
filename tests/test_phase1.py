"""Unit tests for Phase 1 foundation: TOML config loader and loguru setup."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from config import ConfigError, load_config, validate_config


class TestConfigLoader(unittest.TestCase):
    def test_load_default_config(self) -> None:
        cfg = load_config(user_path=None)
        self.assertEqual(cfg["app"]["name"], "TAEL")
        self.assertEqual(cfg["app"]["version"], "6.0.0")
        self.assertTrue(cfg["app"]["offline_only"])
        self.assertEqual(cfg["rag"]["embedding_dim"], 384)
        self.assertFalse(cfg["security"]["allow_network_tools"])
        self.assertTrue(cfg["prompt_enhancement"]["require_human_approval"])

    def test_deep_merge_user_overrides(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            user_toml = Path(tmp) / "user.toml"
            user_toml.write_text(
                "[model]\nthreads = 2\ntemperature = 0.2\n\n[memory]\nremember_long_term = true\n",
                encoding="utf-8",
            )
            cfg = load_config(user_path=user_toml)
            self.assertEqual(cfg["model"]["threads"], 2)
            self.assertAlmostEqual(cfg["model"]["temperature"], 0.2)
            self.assertEqual(cfg["model"]["context_length"], 4096)
            self.assertTrue(cfg["memory"]["remember_long_term"])
            self.assertTrue(cfg["memory"]["remember_chats"])

    def test_invalid_ram_threshold_order_rejected(self) -> None:
        cfg = load_config(user_path=None)
        cfg["hardware"]["critical_free_ram_mb"] = 3000
        with self.assertRaises(ConfigError):
            validate_config(cfg)

    def test_invalid_embedding_dim_rejected(self) -> None:
        cfg = load_config(user_path=None)
        cfg["rag"]["embedding_dim"] = 768
        with self.assertRaises(ConfigError):
            validate_config(cfg)

    def test_invalid_bool_as_int_rejected(self) -> None:
        cfg = load_config(user_path=None)
        cfg["model"]["threads"] = True  # type: ignore[assignment]
        with self.assertRaises(ConfigError):
            validate_config(cfg)

    def test_logging_setup_if_loguru_installed(self) -> None:
        try:
            import loguru  # noqa: F401
        except ImportError:
            self.skipTest("loguru not installed yet")
        from loguru import logger

        from ai.logging_config import setup_logging

        with tempfile.TemporaryDirectory() as tmp:
            cfg = load_config(user_path=None)
            cfg["logging"]["console"] = False
            log_path = setup_logging(config=cfg, logs_dir=tmp)
            logger.info("Phase 1 test log entry")
            logger.remove()
            self.assertTrue(log_path.is_file())
            content = log_path.read_text(encoding="utf-8")
            self.assertIn("Phase 1 test log entry", content)


if __name__ == "__main__":
    unittest.main()
