"""Local filesystem path validation helpers (Milestone 7)."""

from __future__ import annotations

from pathlib import Path


class UnsafePathError(ValueError):
    """Raised when a user/IPC file path fails safety validation."""


def validate_safe_local_path(raw_path: str | Path, *, must_exist: bool = True) -> Path:
    """Canonicalize a local path and reject device paths, null bytes, or non-files."""
    text = str(raw_path).strip()
    if not text or "\x00" in text:
        raise UnsafePathError("Invalid empty or null-byte file path.")
    if text.startswith(("\\\\.\\", "\\\\?\\")):
        raise UnsafePathError(f"Windows device namespace path rejected: {text}")

    resolved = Path(text).expanduser().resolve()
    if must_exist and not resolved.is_file():
        raise UnsafePathError(f"Target path is not an existing regular file: {resolved}")
    return resolved
