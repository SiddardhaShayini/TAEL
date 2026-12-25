"""Pre-flight hardware resource budgeter for 8 GB RAM / CPU-only safety (Milestone 5)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Optional

from ai.hardware.monitor import HardwareMonitor


@dataclass(frozen=True)
class BudgetCheckResult:
    """Outcome of a pre-flight RAM/tier safety check."""

    allowed: bool
    required_mb: float
    available_mb: float
    error_code: str = ""
    message: str = ""


class ResourceBudgeter:
    """Prevents OOM crashes by checking RAM fit before heavy model or RAG operations."""

    def __init__(
        self,
        hardware_monitor: HardwareMonitor,
        app_config: Optional[Dict[str, Any]] = None,
        *,
        min_os_headroom_mb: float = 1024.0,
    ) -> None:
        self.hardware_monitor = hardware_monitor
        self.config = app_config or {}
        self.min_os_headroom_mb = float(min_os_headroom_mb)

    @staticmethod
    def estimate_gguf_ram_mb(model_path: Path, context_length: int = 4096) -> float:
        """Estimate runtime RAM required for a GGUF file + KV cache."""
        if not model_path.is_file():
            return 0.0
        file_mb = model_path.stat().st_size / (1024.0 * 1024.0)
        kv_overhead_mb = max(128.0, (context_length / 4096.0) * 256.0)
        return round((file_mb * 1.15) + kv_overhead_mb, 1)

    def check_model_load(self, model_path: Path) -> BudgetCheckResult:
        """Verify there is enough free RAM to load a GGUF without thrashing an 8 GB system."""
        snapshot, policy = self.hardware_monitor.sample_once()
        if not model_path.is_file():
            return BudgetCheckResult(
                allowed=False,
                required_mb=0.0,
                available_mb=snapshot.available_ram_mb,
                error_code="TAEL_ERR_MODEL_NOT_FOUND",
                message=f"GGUF model file not found: {model_path}",
            )

        ctx = int(self.config.get("model", {}).get("context_length", 4096))
        required_mb = self.estimate_gguf_ram_mb(model_path, context_length=ctx)

        if policy.tier == "emergency":
            return BudgetCheckResult(
                allowed=False,
                required_mb=required_mb,
                available_mb=snapshot.available_ram_mb,
                error_code="TAEL_ERR_RAM_PRESSURE",
                message=(
                    f"Cannot load model in Emergency RAM tier "
                    f"(available {snapshot.available_ram_mb:.0f} MB)."
                ),
            )

        if snapshot.available_ram_mb < (required_mb + self.min_os_headroom_mb * 0.5):
            return BudgetCheckResult(
                allowed=False,
                required_mb=required_mb,
                available_mb=snapshot.available_ram_mb,
                error_code="TAEL_ERR_RAM_PRESSURE",
                message=(
                    f"Model requires ~{required_mb:.0f} MB RAM, but only "
                    f"{snapshot.available_ram_mb:.0f} MB is currently available. "
                    "Close unused apps or choose a smaller quantization."
                ),
            )

        return BudgetCheckResult(
            allowed=True,
            required_mb=required_mb,
            available_mb=snapshot.available_ram_mb,
        )

    def check_rag_ingest(self, file_path: Path) -> BudgetCheckResult:
        """Verify system RAM is not in Critical/Emergency pressure before indexing."""
        snapshot, policy = self.hardware_monitor.sample_once()
        if policy.pause_rag_indexing:
            return BudgetCheckResult(
                allowed=False,
                required_mb=180.0,
                available_mb=snapshot.available_ram_mb,
                error_code="TAEL_ERR_RAG_PAUSED",
                message=policy.warning_message or "RAG indexing paused due to low available RAM.",
            )
        return BudgetCheckResult(
            allowed=True,
            required_mb=180.0,
            available_mb=snapshot.available_ram_mb,
        )
