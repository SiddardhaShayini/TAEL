"""Unit tests for TAEL v6.0 Milestone 5: updater & plugin manifest contracts."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest

REPO_ROOT = Path(__file__).resolve().parents[1]
TAEL_CORE_DIR = REPO_ROOT / "tael-core"
if str(TAEL_CORE_DIR) not in sys.path:
    sys.path.insert(0, str(TAEL_CORE_DIR))

from tael_core.plugins import discover_plugins, validate_plugin_dir
from tael_core.updater import (
    check_for_updates,
    is_newer_version,
    parse_update_manifest,
    verify_update_payload,
)


class TestTaelCoreMilestone5(unittest.TestCase):
    def test_updater_semver_manifest_and_offline_guard(self) -> None:
        self.assertTrue(is_newer_version("6.0.0", "6.1.0"))
        self.assertFalse(is_newer_version("6.0.0", "6.0.0"))

        offline_res = check_for_updates("6.0.0", offline_only=True, manifest_url="https://example.com/latest.json")
        self.assertEqual(offline_res["status"], "offline_blocked")
        self.assertFalse(offline_res["update_available"])

        with tempfile.TemporaryDirectory() as tmp:
            payload = Path(tmp) / "TAEL_6.1.0_setup.exe"
            payload.write_bytes(b"tael-installer-bytes")
            digest = hashlib.sha256(b"tael-installer-bytes").hexdigest()

            raw_manifest = json.dumps(
                {
                    "version": "6.1.0",
                    "build": "20261225",
                    "release_notes": "Adds TAEL Agent foundation.",
                    "download_url": "https://github.com/SiddardhaShayini/TAEL/releases/download/v6.1.0/TAEL_6.1.0_setup.exe",
                    "sha256": digest,
                }
            )
            manifest = parse_update_manifest(raw_manifest)
            self.assertEqual(manifest.version, "6.1.0")
            self.assertTrue(verify_update_payload(payload, manifest.sha256))
            self.assertFalse(verify_update_payload(payload, "0" * 64))

    def test_plugin_manifest_and_permissions_validation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            plugins_root = Path(tmp) / "plugins"
            good = plugins_root / "sample-notes"
            good.mkdir(parents=True)
            (good / "manifest.toml").write_text(
                'id = "sample-notes"\n'
                'name = "Sample Notes"\n'
                'version = "0.1.0"\n'
                'tael_min_version = "6.0.0"\n'
                'entrypoint = "runtime/main.py"\n'
                'capabilities = ["ui_panel"]\n',
                encoding="utf-8",
            )
            (good / "permissions.toml").write_text(
                "fs_read = true\nfs_write = false\ntools = false\nui_panel = true\nnetwork = false\n",
                encoding="utf-8",
            )

            bad = plugins_root / "broken-plugin"
            bad.mkdir(parents=True)

            results = discover_plugins(plugins_root)
            by_name = {Path(r.plugin_dir).name: r for r in results}
            self.assertTrue(by_name["sample-notes"].valid)
            self.assertTrue(by_name["sample-notes"].permissions.fs_read)
            self.assertFalse(by_name["broken-plugin"].valid)
            self.assertEqual(validate_plugin_dir(bad).error, "Missing manifest.toml")


if __name__ == "__main__":
    unittest.main()
