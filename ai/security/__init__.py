"""Security hardening, PermissionGate, and path validation for TAEL AI v5."""

from ai.security.path_guard import PathGuard, UnsafePathError, validate_safe_local_path
from ai.security.permission_gate import (
    PermissionDecision,
    PermissionDeniedError,
    PermissionGate,
    RiskLevel,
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
