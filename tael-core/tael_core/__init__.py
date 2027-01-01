"""TAEL Core — Shared local-first AI foundation for TAEL AI v5 and TAEL Agent v6."""

from __future__ import annotations

from pathlib import Path
import sys

CORE_API_VERSION = "1.0.0"

# Ensure repository root is importable when tael-core is imported directly from source.
_REPO_ROOT = Path(__file__).resolve().parents[2]
if (_REPO_ROOT / "ai").is_dir() and str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from tael_core.progress import format_progress_label, make_progress_event  # noqa: E402
from tael_core.router import CapabilityRouter, RoutingDecision  # noqa: E402

__all__ = [
    "CORE_API_VERSION",
    "CapabilityRouter",
    "RoutingDecision",
    "format_progress_label",
    "make_progress_event",
]
