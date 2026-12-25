"""Unit tests for TAEL v6.0 Milestone 2: tael-core configuration and permissions."""

from __future__ import annotations

from pathlib import Path
import sys
import tempfile
import unittest

REPO_ROOT = Path(__file__).resolve().parents[1]
TAEL_CORE_DIR = REPO_ROOT / "tael-core"
if str(TAEL_CORE_DIR) not in sys.path:
    sys.path.insert(0, str(TAEL_CORE_DIR))

from tael_core.configuration import (
    ConfigError,
    load_config,
    load_user_overrides,
    reset_user_overrides,
    set_config_key,
    write_user_overrides,
)
from tael_core.permissions import PermissionPolicyStore


class TestTaelCoreMilestone2(unittest.TestCase):
    def test_user_toml_layered_override_and_reset(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            user_toml = Path(tmp) / "user.toml"
            merged = set_config_key("model.temperature", 0.35, user_path=user_toml)
            self.assertEqual(merged["model"]["temperature"], 0.35)
            self.assertTrue(user_toml.exists())

            overrides = load_user_overrides(user_toml)
            self.assertEqual(overrides["model"]["temperature"], 0.35)

            reloaded = load_config(user_path=user_toml)
            self.assertEqual(reloaded["model"]["temperature"], 0.35)

            reset = reset_user_overrides(user_path=user_toml)
            self.assertFalse(user_toml.exists())
            self.assertEqual(reset["model"]["temperature"], 0.7)

    def test_invalid_config_override_rejected_atomically(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            user_toml = Path(tmp) / "user.toml"
            write_user_overrides({"model": {"threads": 2}}, user_path=user_toml)

            with self.assertRaises(ConfigError):
                set_config_key("model.temperature", 5.0, user_path=user_toml)

            overrides = load_user_overrides(user_toml)
            self.assertEqual(overrides["model"]["threads"], 2)
            self.assertNotIn("temperature", overrides["model"])

    def test_permission_policy_store_offline_lock(self) -> None:
        store = PermissionPolicyStore(offline_only=True)
        self.assertEqual(store.get_mode("internet"), "deny")
        self.assertEqual(store.set_mode("internet", "allow"), "deny")
        self.assertEqual(store.set_mode("file_read", "allow"), "allow")

        online_store = PermissionPolicyStore(offline_only=False)
        self.assertEqual(online_store.set_mode("internet", "ask"), "ask")


if __name__ == "__main__":
    unittest.main()
