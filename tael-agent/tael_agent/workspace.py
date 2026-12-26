"""Session Workspace Selection and PathGuard enforcement for TAEL Agent v6.1."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from tael_core.security import PathGuard, UnsafePathError


@dataclass(frozen=True)
class WorkspaceSession:
    """Validated approved workspace root(s) for a single Agent run/session."""

    root: Path
    guard: PathGuard

    @classmethod
    def from_path(cls, workspace_path: str | Path) -> "WorkspaceSession":
        guard = PathGuard([workspace_path])
        return cls(root=guard.primary_root, guard=guard)

    def resolve_path(
        self,
        raw_path: str | Path,
        *,
        must_exist: bool = False,
        must_be_file: bool = False,
        must_be_dir: bool = False,
    ) -> Path:
        return self.guard.resolve_in_workspace(
            raw_path,
            must_exist=must_exist,
            must_be_file=must_be_file,
            must_be_dir=must_be_dir,
        )

    def is_allowed(self, raw_path: str | Path) -> bool:
        return self.guard.is_allowed(raw_path)


def validate_workspace_root(workspace_path: Optional[str | Path]) -> PathGuard:
    """Validate a user-selected workspace folder and return a PathGuard."""
    if workspace_path is None or not str(workspace_path).strip():
        raise UnsafePathError("Workspace folder must be selected before running workspace tools.")
    return PathGuard([workspace_path])


__all__ = ["PathGuard", "UnsafePathError", "WorkspaceSession", "validate_workspace_root"]
