"""Unit tests for TAEL v6.0 Milestone 2: tael-core configuration and permissions."""

from __future__ import annotations

from pathlib import Path
import pytest

from tael_core.configuration import (
    ConfigError,
    load_config,
    load_user_overrides,
    reset_user_overrides,
    set_config_key,
    write_user_overrides,
)
from tael_core.permissions import PermissionPolicyStore


def test_user_toml_layered_override_and_reset(tmp_path: Path) -> None:
    user_toml = tmp_path / "user.toml"
    merged = set_config_key("model.temperature", 0.35, user_path=user_toml)
    assert merged["model"]["temperature"] == 0.35
    assert user_toml.exists()

    overrides = load_user_overrides(user_toml)
    assert overrides["model"]["temperature"] == 0.35

    reloaded = load_config(user_path=user_toml)
    assert reloaded["model"]["temperature"] == 0.35

    reset = reset_user_overrides(user_path=user_toml)
    assert not user_toml.exists()
    assert reset["model"]["temperature"] == 0.7


def test_invalid_config_override_rejected_atomically(tmp_path: Path) -> None:
    user_toml = tmp_path / "user.toml"
    write_user_overrides({"model": {"threads": 2}}, user_path=user_toml)

    with pytest.raises(ConfigError):
        set_config_key("model.temperature", 5.0, user_path=user_toml)

    # Prior valid override must remain intact after failed write.
    overrides = load_user_overrides(user_toml)
    assert overrides["model"]["threads"] == 2
    assert "temperature" not in overrides["model"]


def test_permission_policy_store_offline_lock() -> None:
    store = PermissionPolicyStore(offline_only=True)
    assert store.get_mode("internet") == "deny"
    assert store.set_mode("internet", "allow") == "deny"
    assert store.set_mode("file_read", "allow") == "allow"

    online_store = PermissionPolicyStore(offline_only=False)
    assert online_store.set_mode("internet", "ask") == "ask"
