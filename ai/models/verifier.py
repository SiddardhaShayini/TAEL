"""Offline SHA-256 checksum verifier for GGUF models and installers (Milestone 8)."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any, Dict

from ai.security import validate_safe_local_path


def verify_file_sha256(file_path: Path | str, expected_sha256: str = "") -> Dict[str, Any]:
    """Compute SHA-256 of a local file in 64 KB chunks and optionally compare to expected."""
    safe_path = validate_safe_local_path(file_path, must_exist=True)
    h = hashlib.sha256()
    with safe_path.open("rb") as fh:
        for block in iter(lambda: fh.read(65536), b""):
            h.update(block)
    actual = h.hexdigest().lower()
    expected = expected_sha256.strip().lower()
    matched = (actual == expected) if expected else True
    return {
        "file_path": str(safe_path),
        "sha256": actual,
        "expected": expected,
        "matched": matched,
    }
