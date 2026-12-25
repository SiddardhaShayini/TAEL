"""Shared IPC contract loader backed by shared/ipc_contract.json."""

from __future__ import annotations

from functools import lru_cache
import json
from pathlib import Path
from typing import Any, Dict

_SHARED_IPC_CONTRACT_PATH = Path(__file__).resolve().parents[2] / "shared" / "ipc_contract.json"


@lru_cache(maxsize=1)
def load_ipc_contract(path: Path = _SHARED_IPC_CONTRACT_PATH) -> Dict[str, Any]:
    """Load canonical worker IPC commands and events."""
    with path.open("r", encoding="utf-8") as fh:
        return dict(json.load(fh))
