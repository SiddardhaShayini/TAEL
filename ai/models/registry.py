"""Local GGUF model registry helpers for TAEL AI v5."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List

from config.config_loader import PROJECT_ROOT, load_config
from database.db_manager import DatabaseManager


def infer_quantization(filename: str) -> str:
    """Extract common GGUF quantization tag (e.g., Q4_K_M) from a filename."""
    upper = filename.upper()
    for tag in ("Q4_K_M", "Q4_K_S", "Q5_K_M", "Q5_K_S", "Q6_K", "Q8_0", "Q3_K_M", "Q2_K"):
        if tag in upper:
            return tag
    return "GGUF"


def sync_local_models(
    db: DatabaseManager,
    config: Dict[str, Any] | None = None,
) -> List[Dict[str, Any]]:
    """Register the configured default model and any .gguf files found in models_dir."""
    cfg = config or load_config()
    model_cfg = cfg["model"]
    models_rel = Path(cfg["paths"]["models_dir"])
    models_dir = models_rel if models_rel.is_absolute() else PROJECT_ROOT / models_rel

    default_id = str(model_cfg["default_id"])
    default_file = Path(str(model_cfg["default_file"]))
    default_ctx = int(model_cfg.get("context_length", 4096))

    if models_dir.is_dir():
        for gguf in sorted(models_dir.glob("*.gguf")):
            rel_path = str(gguf.relative_to(PROJECT_ROOT)).replace("\\", "/") if gguf.is_relative_to(PROJECT_ROOT) else str(gguf)
            is_def = gguf.name == default_file.name
            model_id = default_id if is_def else gguf.stem.lower().replace(" ", "-")
            db.models.register(
                model_id=model_id,
                name=gguf.stem,
                file_path=rel_path,
                quantization=infer_quantization(gguf.name),
                context_length=default_ctx,
                is_default=is_def,
            )

    return db.models.list_all()
