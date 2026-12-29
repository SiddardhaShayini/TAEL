"""Local filesystem path validation and workspace PathGuard (v5 M7 + v6.1 M2)."""

from __future__ import annotations

import os
from pathlib import Path
import stat
from typing import Iterable, List, Optional, Sequence


class UnsafePathError(ValueError):
    """Raised when a user/IPC file path fails safety validation."""


def _check_raw_path_text(raw_path: str | Path) -> str:
    text = str(raw_path).strip()
    if not text or "\x00" in text:
        raise UnsafePathError("Invalid empty or null-byte file path.")
    if text.startswith(("\\\\.\\", "\\\\?\\")):
        raise UnsafePathError(f"Windows device namespace path rejected: {text}")
    if text.startswith("\\\\") or text.startswith("//"):
        raise UnsafePathError(f"Network/UNC path rejected: {text}")
    return text


def _is_reparse_or_symlink(p: Path) -> bool:
    if p.is_symlink():
        return True
    try:
        st = os.lstat(p)
        attrs = getattr(st, "st_file_attributes", 0)
        reparse_flag = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x0400)
        if attrs and (attrs & reparse_flag):
            return True
    except OSError:
        return False
    return False


def _reject_symlinks_or_junctions(path: Path, stop_at: Optional[Path] = None) -> None:
    """Reject symlinks or Windows NTFS junctions along path up to stop_at."""
    curr = path
    while True:
        if _is_reparse_or_symlink(curr):
            raise UnsafePathError(f"Symlink or junction rejected by PathGuard: {curr}")
        if stop_at is not None and curr == stop_at:
            break
        parent = curr.parent
        if parent == curr:
            break
        curr = parent


def validate_safe_local_path(raw_path: str | Path, *, must_exist: bool = True) -> Path:
    """Canonicalize a local path and reject device paths, null bytes, symlinks, or non-files."""
    text = _check_raw_path_text(raw_path)
    raw = Path(text).expanduser()
    _reject_symlinks_or_junctions(raw)
    resolved = raw.resolve()
    if must_exist and not resolved.is_file():
        raise UnsafePathError(f"Target path is not an existing regular file: {resolved}")
    return resolved


class PathGuard:
    """Restricts all file operations to one or more user-approved workspace root directories."""

    def __init__(self, approved_roots: Sequence[str | Path]) -> None:
        if not approved_roots:
            raise UnsafePathError("At least one approved workspace root is required.")
        roots: List[Path] = []
        for root in approved_roots:
            text = _check_raw_path_text(root)
            raw_root = Path(text).expanduser()
            _reject_symlinks_or_junctions(raw_root)
            resolved = raw_root.resolve()
            if not resolved.is_dir():
                raise UnsafePathError(f"Approved workspace root must be an existing directory: {resolved}")
            roots.append(resolved)
        self._roots: tuple[Path, ...] = tuple(roots)

    @property
    def roots(self) -> tuple[Path, ...]:
        return self._roots

    @property
    def primary_root(self) -> Path:
        return self._roots[0]

    def resolve_in_workspace(
        self,
        raw_path: str | Path,
        *,
        must_exist: bool = False,
        must_be_file: bool = False,
        must_be_dir: bool = False,
    ) -> Path:
        """Resolve a relative or absolute path and verify it stays inside an approved root."""
        text = _check_raw_path_text(raw_path)
        candidate = Path(text).expanduser()
        if not candidate.is_absolute():
            candidate = self._roots[0] / candidate
        _reject_symlinks_or_junctions(candidate)
        resolved = candidate.resolve()

        matched_root = next(
            (root for root in self._roots if resolved == root or resolved.is_relative_to(root)),
            None,
        )
        if matched_root is None:
            raise UnsafePathError(
                f"Path '{resolved}' is outside approved workspace root(s): "
                f"{[str(r) for r in self._roots]}"
            )
        _reject_symlinks_or_junctions(resolved, stop_at=matched_root)

        if must_exist and not resolved.exists():
            raise UnsafePathError(f"Target path does not exist: {resolved}")
        if must_be_file and not resolved.is_file():
            raise UnsafePathError(f"Target path is not a regular file: {resolved}")
        if must_be_dir and not resolved.is_dir():
            raise UnsafePathError(f"Target path is not a directory: {resolved}")
        return resolved

    def is_allowed(self, raw_path: str | Path) -> bool:
        try:
            self.resolve_in_workspace(raw_path, must_exist=False)
            return True
        except UnsafePathError:
            return False

    @classmethod
    def from_roots(cls, roots: Iterable[str | Path]) -> "PathGuard":
        return cls(list(roots))
