"""Layered TOML configuration management for tael-core.

Loads ``config/default.toml`` as the immutable baseline, deep-merges optional
overrides from ``config/user.toml``, validates bounds, and supports atomic
updates to ``config/user.toml``.
"""

from __future__ import annotations

from copy import deepcopy
import os
from pathlib import Path
import tempfile
import tomllib
from typing import Any

import tael_core  # noqa: F401

from config.config_loader import (
    DEFAULT_CONFIG_PATH,
    DEFAULT_USER_CONFIG_PATH,
    ConfigError,
    load_config,
    validate_config,
)


def _format_toml_value(value: Any) -> str:
    """Serialize a Python scalar or list into a valid TOML literal."""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        return repr(value)
    if isinstance(value, str):
        escaped = (
            value.replace("\\", "\\\\")
            .replace('"', '\\"')
            .replace("\n", "\\n")
            .replace("\r", "\\r")
            .replace("\t", "\\t")
        )
        return f'"{escaped}"'
    if isinstance(value, list):
        inner = ", ".join(_format_toml_value(item) for item in value)
        return f"[{inner}]"
    raise ConfigError(f"Unsupported TOML value type: {type(value).__name__}")


def serialize_toml(data: dict[str, Any]) -> str:
    """Serialize a nested dict of TOML tables/keys into deterministic TOML text."""
    lines: list[str] = [
        "# TAEL User Configuration Overrides",
        "# Managed by TAEL Settings UI; merged on top of config/default.toml.",
        "",
    ]
    top_scalars = [(k, v) for k, v in data.items() if not isinstance(v, dict)]
    for key, value in sorted(top_scalars):
        lines.append(f"{key} = {_format_toml_value(value)}")
    if top_scalars:
        lines.append("")

    def _emit_table(prefix: str, table: dict[str, Any]) -> None:
        scalars = [(k, v) for k, v in table.items() if not isinstance(v, dict)]
        subtables = [(k, v) for k, v in table.items() if isinstance(v, dict)]
        if scalars:
            lines.append(f"[{prefix}]")
            for key, value in sorted(scalars):
                lines.append(f"{key} = {_format_toml_value(value)}")
            lines.append("")
        for subkey, subval in sorted(subtables):
            _emit_table(f"{prefix}.{subkey}", subval)

    for section, value in sorted(data.items()):
        if isinstance(value, dict):
            _emit_table(section, value)

    return "\n".join(lines).rstrip() + "\n"


def load_user_overrides(user_path: Path = DEFAULT_USER_CONFIG_PATH) -> dict[str, Any]:
    """Load raw user overrides from ``config/user.toml`` if present."""
    if not user_path.exists():
        return {}
    with user_path.open("rb") as fh:
        parsed = tomllib.load(fh)
    return dict(parsed) if isinstance(parsed, dict) else {}


def _deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    merged = deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = _deep_merge(merged[key], value)
        else:
            merged[key] = deepcopy(value)
    return merged


def write_user_overrides(
    patch: dict[str, Any],
    *,
    default_path: Path = DEFAULT_CONFIG_PATH,
    user_path: Path = DEFAULT_USER_CONFIG_PATH,
) -> dict[str, Any]:
    """Validate and atomically merge ``patch`` into ``config/user.toml``."""
    current_overrides = load_user_overrides(user_path)
    next_overrides = _deep_merge(current_overrides, patch)

    baseline = load_config(default_path=default_path, user_path=None)
    merged = _deep_merge(baseline, next_overrides)
    validate_config(merged)

    user_path.parent.mkdir(parents=True, exist_ok=True)
    toml_text = serialize_toml(next_overrides)
    fd, tmp_name = tempfile.mkstemp(
        prefix=".user_toml_",
        suffix=".tmp",
        dir=str(user_path.parent),
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(toml_text)
        os.replace(tmp_name, user_path)
    except Exception:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise

    return merged


def set_config_key(
    dotted_key: str,
    value: Any,
    *,
    default_path: Path = DEFAULT_CONFIG_PATH,
    user_path: Path = DEFAULT_USER_CONFIG_PATH,
) -> dict[str, Any]:
    """Set a dotted key (e.g. ``model.temperature``) in ``config/user.toml``."""
    parts = [p.strip() for p in dotted_key.split(".") if p.strip()]
    if len(parts) < 2:
        raise ConfigError(f"Config key must be 'section.key', got: {dotted_key!r}")
    patch: dict[str, Any] = {}
    cursor = patch
    for part in parts[:-1]:
        cursor[part] = {}
        cursor = cursor[part]
    cursor[parts[-1]] = value
    return write_user_overrides(patch, default_path=default_path, user_path=user_path)


def reset_user_overrides(
    *,
    default_path: Path = DEFAULT_CONFIG_PATH,
    user_path: Path = DEFAULT_USER_CONFIG_PATH,
) -> dict[str, Any]:
    """Remove ``config/user.toml`` and return the validated default configuration."""
    if user_path.exists():
        user_path.unlink()
    return load_config(default_path=default_path, user_path=None)


__all__ = [
    "ConfigError",
    "DEFAULT_CONFIG_PATH",
    "DEFAULT_USER_CONFIG_PATH",
    "load_config",
    "load_user_overrides",
    "reset_user_overrides",
    "serialize_toml",
    "set_config_key",
    "validate_config",
    "write_user_overrides",
]
