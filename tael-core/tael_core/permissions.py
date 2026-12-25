"""Permission policy store and offline-first enforcement for tael-core."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Literal

import tael_core  # noqa: F401
from tael_core.security import PermissionDecision, PermissionDeniedError, PermissionGate, RiskLevel

PermissionMode = Literal["allow", "deny", "ask"]

DEFAULT_TOOL_POLICIES: Dict[str, PermissionMode] = {
    "file_read": "ask",
    "file_write": "ask",
    "terminal": "deny",
    "internet": "deny",
}


@dataclass(slots=True)
class PermissionPolicyStore:
    """Tracks user-configured capability policies shared by Assistant and Agent."""

    offline_only: bool = True
    policies: Dict[str, PermissionMode] | None = None

    def __post_init__(self) -> None:
        merged = dict(DEFAULT_TOOL_POLICIES)
        if self.policies:
            merged.update(self.policies)
        self.policies = merged

    def get_mode(self, capability: str) -> PermissionMode:
        """Return effective permission mode, enforcing offline lock for network."""
        if self.offline_only and capability == "internet":
            return "deny"
        assert self.policies is not None
        return self.policies.get(capability, "ask")

    def set_mode(self, capability: str, mode: PermissionMode) -> PermissionMode:
        """Update policy for a capability (internet stays denied while offline_only is True)."""
        if mode not in ("allow", "deny", "ask"):
            raise ValueError(f"Invalid permission mode: {mode!r}")
        assert self.policies is not None
        if self.offline_only and capability == "internet":
            self.policies[capability] = "deny"
            return "deny"
        self.policies[capability] = mode
        return mode

    def to_dict(self) -> Dict[str, PermissionMode]:
        """Return effective policies with offline lock applied."""
        assert self.policies is not None
        return {cap: self.get_mode(cap) for cap in self.policies}


__all__ = [
    "DEFAULT_TOOL_POLICIES",
    "PermissionDecision",
    "PermissionDeniedError",
    "PermissionGate",
    "PermissionMode",
    "PermissionPolicyStore",
    "RiskLevel",
]
