"""Core security, PermissionGate, and path validation exports."""

from __future__ import annotations

import tael_core  # noqa: F401

from ai.security import (
    PathGuard,
    PermissionDecision,
    PermissionDeniedError,
    PermissionGate,
    RiskLevel,
    UnsafePathError,
    validate_safe_local_path,
)

__all__ = [
    "PathGuard",
    "PermissionDecision",
    "PermissionDeniedError",
    "PermissionGate",
    "RiskLevel",
    "UnsafePathError",
    "validate_safe_local_path",
]
