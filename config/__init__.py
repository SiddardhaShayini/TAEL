"""TAEL configuration package."""

from config.config_loader import (
    ConfigError,
    DEFAULT_CONFIG_PATH,
    DEFAULT_USER_CONFIG_PATH,
    load_config,
    validate_config,
)

__all__ = [
    "ConfigError",
    "DEFAULT_CONFIG_PATH",
    "DEFAULT_USER_CONFIG_PATH",
    "load_config",
    "validate_config",
]
