"""Redacted diagnostics bundle exporter for TAEL AI v5 (Milestone 5)."""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import platform
from typing import Any, Dict, List, Optional

from ai.hardware import HardwareMonitor
from ai.providers.base import IModelProvider


def _tail_lines(path: Path, max_lines: int = 150) -> List[str]:
    if not path.is_file():
        return []
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    return lines[-max_lines:]


def export_diagnostics_bundle(
    data_root: Path,
    app_config: Dict[str, Any],
    hardware_monitor: HardwareMonitor,
    provider: Optional[IModelProvider] = None,
) -> Path:
    """Write a redacted JSON diagnostics report (no chats, memories, or documents)."""
    logs_dir = data_root / str(app_config.get("paths", {}).get("logs_dir", "logs"))
    logs_dir.mkdir(parents=True, exist_ok=True)

    snapshot, policy = hardware_monitor.sample_once()
    log_file = logs_dir / str(app_config.get("logging", {}).get("log_file", "tael.log"))

    payload: Dict[str, Any] = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "platform": {
            "system": platform.system(),
            "release": platform.release(),
            "machine": platform.machine(),
            "python_version": platform.python_version(),
        },
        "hardware": {
            "snapshot": snapshot.to_dict(),
            "policy": policy.to_dict(),
        },
        "model_health": provider.health() if provider is not None else {},
        "model_statistics": provider.statistics() if provider is not None else {},
        "redacted": True,
        "recent_log_tail": _tail_lines(log_file, max_lines=150),
    }

    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    out_path = logs_dir / f"tael_diagnostics_{stamp}.json"
    out_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    return out_path
