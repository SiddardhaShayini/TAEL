"""Structured error envelope helper backed by shared/error_codes.toml."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from functools import lru_cache
from pathlib import Path
import tomllib
from typing import Any, Dict

from config.config_loader import PROJECT_ROOT

_ERROR_CODES_PATH = PROJECT_ROOT / "shared" / "error_codes.toml"


@dataclass(frozen=True)
class ErrorEnvelope:
    """Typed cross-process error payload."""

    code: str
    message: str
    recoverable: bool = True
    user_action: str = ""
    detail: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@lru_cache(maxsize=1)
def _load_catalog(path: Path = _ERROR_CODES_PATH) -> Dict[str, Dict[str, Any]]:
    if not path.is_file():
        return {}
    with path.open("rb") as fh:
        data = tomllib.load(fh)
    errors = data.get("errors", {})
    return dict(errors) if isinstance(errors, dict) else {}


def build_error_envelope(code: str, detail: str = "") -> ErrorEnvelope:
    """Build a structured ErrorEnvelope from shared/error_codes.toml."""
    entry = _load_catalog().get(code, {})
    return ErrorEnvelope(
        code=code,
        message=str(entry.get("message", detail or "Unexpected TAEL error.")),
        recoverable=bool(entry.get("recoverable", True)),
        user_action=str(entry.get("user_action", "")),
        detail=detail,
    )
