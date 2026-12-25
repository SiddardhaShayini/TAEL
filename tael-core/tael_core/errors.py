"""Structured error envelope backed by shared/error_codes.toml."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from functools import lru_cache
from pathlib import Path
import tomllib
from typing import Any, Dict

_SHARED_ERROR_CODES_PATH = Path(__file__).resolve().parents[2] / "shared" / "error_codes.toml"


@dataclass(frozen=True)
class TaelErrorEnvelope:
    """Typed cross-process error payload."""

    code: str
    message: str
    recoverable: bool = True
    user_action: str = ""
    detail: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@lru_cache(maxsize=1)
def load_error_catalog(path: Path = _SHARED_ERROR_CODES_PATH) -> Dict[str, Dict[str, Any]]:
    """Load canonical TAEL_ERR_* definitions from shared/error_codes.toml."""
    if not path.is_file():
        return {}
    with path.open("rb") as fh:
        data = tomllib.load(fh)
    errors = data.get("errors", {})
    return dict(errors) if isinstance(errors, dict) else {}


def build_error_envelope(code: str, detail: str = "") -> TaelErrorEnvelope:
    """Construct a structured TaelErrorEnvelope from a canonical error code."""
    catalog = load_error_catalog()
    entry = catalog.get(code, {})
    return TaelErrorEnvelope(
        code=code,
        message=str(entry.get("message", detail or "Unexpected TAEL error.")),
        recoverable=bool(entry.get("recoverable", True)),
        user_action=str(entry.get("user_action", "")),
        detail=detail,
    )
