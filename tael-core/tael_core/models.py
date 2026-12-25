"""Core model discovery, GGUF inspection, and RAM-fit compatibility exports."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Dict, Iterable, List, Literal

import tael_core  # noqa: F401

from ai.models.gguf_inspector import GgufMetadata, inspect_gguf
from ai.models.registry import infer_quantization, sync_local_models

CompatibilityStatus = Literal["fits", "tight", "exceeds"]


@dataclass(frozen=True)
class ModelCompatibility:
    """RAM-fit assessment for a GGUF model against current free system RAM."""

    status: CompatibilityStatus
    recommended_ctx: int
    available_ram_mb: float
    estimated_ram_mb: float
    reason: str

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def evaluate_model_compatibility(
    metadata: GgufMetadata,
    *,
    available_ram_mb: float,
) -> ModelCompatibility:
    """Classify whether a GGUF model fits safely in available RAM."""
    est = float(metadata.estimated_ram_mb)
    avail = max(0.0, float(available_ram_mb))

    if avail <= 0.0:
        return ModelCompatibility(
            status="exceeds",
            recommended_ctx=1024,
            available_ram_mb=avail,
            estimated_ram_mb=est,
            reason="Available RAM telemetry unavailable or exhausted.",
        )

    ratio = est / avail
    if ratio <= 0.75:
        return ModelCompatibility(
            status="fits",
            recommended_ctx=min(4096, int(metadata.context_length or 4096)),
            available_ram_mb=round(avail, 1),
            estimated_ram_mb=round(est, 1),
            reason=f"Est. {est:.0f} MB fits comfortably in {avail:.0f} MB free RAM.",
        )
    if ratio <= 0.92:
        return ModelCompatibility(
            status="tight",
            recommended_ctx=2048,
            available_ram_mb=round(avail, 1),
            estimated_ram_mb=round(est, 1),
            reason=f"Est. {est:.0f} MB is tight for {avail:.0f} MB free RAM; n_ctx=2048 recommended.",
        )
    return ModelCompatibility(
        status="exceeds",
        recommended_ctx=1024,
        available_ram_mb=round(avail, 1),
        estimated_ram_mb=round(est, 1),
        reason=f"Est. {est:.0f} MB exceeds safe headroom ({avail:.0f} MB free RAM).",
    )


def discover_gguf_models(search_dirs: Iterable[Path | str]) -> List[Path]:
    """Discover unique .gguf files across ordered search directories."""
    seen_names: set[str] = set()
    found: List[Path] = []
    for raw_dir in search_dirs:
        directory = Path(raw_dir)
        if not directory.is_dir():
            continue
        for candidate in sorted(directory.glob("*.gguf")):
            key = candidate.name.lower()
            if key not in seen_names and candidate.is_file():
                seen_names.add(key)
                found.append(candidate)
    return found


__all__ = [
    "CompatibilityStatus",
    "GgufMetadata",
    "ModelCompatibility",
    "discover_gguf_models",
    "evaluate_model_compatibility",
    "infer_quantization",
    "inspect_gguf",
    "sync_local_models",
]
