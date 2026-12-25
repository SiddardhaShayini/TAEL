"""TOML configuration loader and validator for TAEL AI v5.

Uses Python's built-in ``tomllib`` module with zero external dependencies.
Supports loading ``config/default.toml`` and deep-merging optional overrides
from ``config/user.toml``.
"""

from __future__ import annotations

from copy import deepcopy
import os
from pathlib import Path
from typing import Any
import tomllib

PROJECT_ROOT = Path(os.environ.get("TAEL_PROJECT_ROOT") or Path(__file__).resolve().parent.parent)
DATA_ROOT = Path(os.environ.get("TAEL_DATA_ROOT") or PROJECT_ROOT)
DEFAULT_CONFIG_PATH = PROJECT_ROOT / "config" / "default.toml"
DEFAULT_USER_CONFIG_PATH = DATA_ROOT / "config" / "user.toml"

REQUIRED_SECTIONS: tuple[str, ...] = (
    "app",
    "paths",
    "model",
    "hardware",
    "memory",
    "prompt_enhancement",
    "adaptive_parameters",
    "rag",
    "logging",
    "security",
)


class ConfigError(ValueError):
    """Raised when configuration loading or validation fails."""


def _deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    """Return a deep merge of ``override`` onto ``base`` without mutating inputs."""
    merged = deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = _deep_merge(merged[key], value)
        else:
            merged[key] = deepcopy(value)
    return merged


def _read_toml(path: Path) -> dict[str, Any]:
    """Read and parse a TOML file."""
    try:
        with path.open("rb") as fh:
            data = tomllib.load(fh)
    except FileNotFoundError as exc:
        raise ConfigError(f"Configuration file not found: {path}") from exc
    except tomllib.TOMLDecodeError as exc:
        raise ConfigError(f"Invalid TOML syntax in {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ConfigError(f"Configuration root must be a table in {path}")
    return data


def _require_type(section: str, key: str, value: Any, expected: type | tuple[type, ...]) -> None:
    """Validate a config value type (rejecting bool where int/float is expected)."""
    if expected in (int, float) or (isinstance(expected, tuple) and int in expected):
        if isinstance(value, bool):
            raise ConfigError(f"[{section}].{key} must be numeric, got bool")
    if not isinstance(value, expected):
        raise ConfigError(f"[{section}].{key} has invalid type: {type(value).__name__}")


def validate_config(config: dict[str, Any]) -> dict[str, Any]:
    """Validate required sections, types, and hardware-safe bounds."""
    for section in REQUIRED_SECTIONS:
        if section not in config or not isinstance(config[section], dict):
            raise ConfigError(f"Missing required configuration section: [{section}]")

    # Model bounds
    model = config["model"]
    for key in ("context_length", "max_tokens", "batch_size", "threads"):
        _require_type("model", key, model.get(key), int)
        if model[key] <= 0:
            raise ConfigError(f"[model].{key} must be positive, got {model[key]}")
    _require_type("model", "temperature", model.get("temperature"), (int, float))
    if not (0.0 <= float(model["temperature"]) <= 2.0):
        raise ConfigError("[model].temperature must be between 0.0 and 2.0")
    _require_type("model", "top_p", model.get("top_p"), (int, float))
    if not (0.0 < float(model["top_p"]) <= 1.0):
        raise ConfigError("[model].top_p must be in (0.0, 1.0]")

    # Hardware degradation thresholds must be strictly ordered
    hw = config["hardware"]
    for key in (
        "emergency_free_ram_mb",
        "critical_free_ram_mb",
        "constrained_free_ram_mb",
        "normal_free_ram_mb",
    ):
        _require_type("hardware", key, hw.get(key), (int, float))
    if not (
        hw["emergency_free_ram_mb"]
        < hw["critical_free_ram_mb"]
        < hw["constrained_free_ram_mb"]
        < hw["normal_free_ram_mb"]
    ):
        raise ConfigError(
            "[hardware] RAM thresholds must satisfy: "
            "emergency < critical < constrained < normal"
        )
    _require_type("hardware", "monitor_interval_seconds", hw.get("monitor_interval_seconds"), (int, float))
    if hw["monitor_interval_seconds"] < 0.5:
        raise ConfigError("[hardware].monitor_interval_seconds must be >= 0.5 to avoid busy-polling")

    # Memory switches must be booleans
    memory = config["memory"]
    for key in ("remember_chats", "remember_personal_info", "remember_long_term"):
        _require_type("memory", key, memory.get(key), bool)

    # Human verification gate check (must be boolean)
    pe = config["prompt_enhancement"]
    _require_type("prompt_enhancement", "enabled", pe.get("enabled"), bool)
    _require_type("prompt_enhancement", "require_human_approval", pe.get("require_human_approval"), bool)

    # RAG constraints
    rag = config["rag"]
    for key in ("chunk_size_chars", "chunk_overlap_chars", "embedding_batch_size", "embedding_dim", "top_k"):
        _require_type("rag", key, rag.get(key), int)
    if rag["embedding_dim"] != 384:
        raise ConfigError("[rag].embedding_dim must be 384 to match sqlite-vec schema and bge-small-en-v1.5")
    if rag["chunk_overlap_chars"] >= rag["chunk_size_chars"]:
        raise ConfigError("[rag].chunk_overlap_chars must be smaller than chunk_size_chars")
    if rag["embedding_batch_size"] < 1 or rag["embedding_batch_size"] > 32:
        raise ConfigError("[rag].embedding_batch_size must be between 1 and 32 for RAM safety")

    # Security constraints
    sec = config["security"]
    _require_type("security", "allow_network_tools", sec.get("allow_network_tools"), bool)
    _require_type("security", "default_tool_timeout_seconds", sec.get("default_tool_timeout_seconds"), int)
    _require_type("security", "max_tool_output_bytes", sec.get("max_tool_output_bytes"), int)
    if sec["default_tool_timeout_seconds"] <= 0:
        raise ConfigError("[security].default_tool_timeout_seconds must be positive")
    if sec["max_tool_output_bytes"] <= 0:
        raise ConfigError("[security].max_tool_output_bytes must be positive")

    # Logging
    logging_cfg = config["logging"]
    for key in ("level", "log_file", "rotation", "compression"):
        _require_type("logging", key, logging_cfg.get(key), str)
    _require_type("logging", "retention", logging_cfg.get("retention"), int)
    _require_type("logging", "console", logging_cfg.get("console"), bool)

    return config


def load_config(
    default_path: Path | str = DEFAULT_CONFIG_PATH,
    user_path: Path | str | None = DEFAULT_USER_CONFIG_PATH,
) -> dict[str, Any]:
    """Load default TOML config, merge optional user overrides, and validate."""
    base_cfg = _read_toml(Path(default_path))
    if user_path is not None:
        override_file = Path(user_path)
        if override_file.is_file():
            override_cfg = _read_toml(override_file)
            base_cfg = _deep_merge(base_cfg, override_cfg)
    return validate_config(base_cfg)
