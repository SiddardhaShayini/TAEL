"""Plugin manifest and permissions contract validator (v6.0 preparation only).

In TAEL v6.0, plugins are discovered and validated for schema conformance only;
dynamic third-party plugin execution remains disabled until v6.2+.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
import tomllib
from typing import Any, Dict, List, Optional

import tael_core  # noqa: F401


@dataclass(frozen=True)
class PluginManifest:
    """Metadata declared in ``plugins/<name>/manifest.toml``."""

    id: str
    name: str
    version: str
    tael_min_version: str
    entrypoint: str
    capabilities: tuple[str, ...] = ()

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class PluginPermissions:
    """Capabilities requested in ``plugins/<name>/permissions.toml``."""

    fs_read: bool = False
    fs_write: bool = False
    tools: bool = False
    ui_panel: bool = False
    network: bool = False

    def to_dict(self) -> Dict[str, bool]:
        return asdict(self)


@dataclass(frozen=True)
class PluginValidationResult:
    """Validation outcome for a single plugin folder."""

    plugin_dir: str
    valid: bool
    manifest: Optional[PluginManifest] = None
    permissions: Optional[PluginPermissions] = None
    error: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "plugin_dir": self.plugin_dir,
            "valid": self.valid,
            "manifest": self.manifest.to_dict() if self.manifest else None,
            "permissions": self.permissions.to_dict() if self.permissions else None,
            "error": self.error,
        }


def validate_plugin_dir(plugin_dir: Path | str) -> PluginValidationResult:
    """Validate ``manifest.toml`` and ``permissions.toml`` inside a plugin directory."""
    root = Path(plugin_dir)
    manifest_path = root / "manifest.toml"
    perms_path = root / "permissions.toml"

    if not manifest_path.is_file():
        return PluginValidationResult(
            plugin_dir=str(root),
            valid=False,
            error="Missing manifest.toml",
        )
    if not perms_path.is_file():
        return PluginValidationResult(
            plugin_dir=str(root),
            valid=False,
            error="Missing permissions.toml",
        )

    try:
        with manifest_path.open("rb") as fh:
            m_data = tomllib.load(fh)
        with perms_path.open("rb") as fh:
            p_data = tomllib.load(fh)
    except tomllib.TOMLDecodeError as exc:
        return PluginValidationResult(
            plugin_dir=str(root),
            valid=False,
            error=f"Invalid TOML syntax: {exc}",
        )

    for required in ("id", "name", "version", "tael_min_version", "entrypoint"):
        val = m_data.get(required)
        if not isinstance(val, str) or not val.strip():
            return PluginValidationResult(
                plugin_dir=str(root),
                valid=False,
                error=f"manifest.toml missing required string field '{required}'",
            )

    raw_caps = m_data.get("capabilities", [])
    if not isinstance(raw_caps, list) or not all(isinstance(c, str) for c in raw_caps):
        return PluginValidationResult(
            plugin_dir=str(root),
            valid=False,
            error="manifest.toml 'capabilities' must be a list of strings",
        )

    manifest = PluginManifest(
        id=m_data["id"].strip(),
        name=m_data["name"].strip(),
        version=m_data["version"].strip(),
        tael_min_version=m_data["tael_min_version"].strip(),
        entrypoint=m_data["entrypoint"].strip(),
        capabilities=tuple(c.strip() for c in raw_caps if c.strip()),
    )
    permissions = PluginPermissions(
        fs_read=bool(p_data.get("fs_read", False)),
        fs_write=bool(p_data.get("fs_write", False)),
        tools=bool(p_data.get("tools", False)),
        ui_panel=bool(p_data.get("ui_panel", False)),
        network=bool(p_data.get("network", False)),
    )
    return PluginValidationResult(
        plugin_dir=str(root),
        valid=True,
        manifest=manifest,
        permissions=permissions,
    )


def discover_plugins(plugins_dir: Path | str) -> List[PluginValidationResult]:
    """Scan ``plugins/`` subdirectories and return validation results (never executing code)."""
    root = Path(plugins_dir)
    if not root.is_dir():
        return []
    results: List[PluginValidationResult] = []
    for child in sorted(root.iterdir()):
        if child.is_dir() and not child.name.startswith("."):
            results.append(validate_plugin_dir(child))
    return results


__all__ = [
    "PluginManifest",
    "PluginPermissions",
    "PluginValidationResult",
    "discover_plugins",
    "validate_plugin_dir",
]
