"""Rotating file logging setup for TAEL AI v5 using loguru.

Configured with bounded file size, retention count, zip compression, and
``enqueue=False`` so no extra background logging thread stays alive.
"""

from __future__ import annotations

from pathlib import Path
import sys
from typing import Any

from loguru import logger

from config.config_loader import DATA_ROOT

LOG_FORMAT = (
    "{time:YYYY-MM-DD HH:mm:ss.SSS} | {level:<8} | "
    "{name}:{function}:{line} - {message}"
)


def setup_logging(
    config: dict[str, Any] | None = None,
    logs_dir: Path | str | None = None,
) -> Path:
    """Configure loguru handlers for rotating file logging.

    Returns the resolved path to the active log file.
    """
    log_cfg = (config or {}).get("logging", {})
    paths_cfg = (config or {}).get("paths", {})

    level = str(log_cfg.get("level", "INFO")).upper()
    log_file_name = str(log_cfg.get("log_file", "tael.log"))
    rotation = str(log_cfg.get("rotation", "5 MB"))
    retention = log_cfg.get("retention", 3)
    compression = str(log_cfg.get("compression", "zip"))
    enable_console = bool(log_cfg.get("console", True))

    if logs_dir is not None:
        resolved_dir = Path(logs_dir)
    else:
        rel_dir = Path(paths_cfg.get("logs_dir", "logs"))
        resolved_dir = rel_dir if rel_dir.is_absolute() else DATA_ROOT / rel_dir

    resolved_dir.mkdir(parents=True, exist_ok=True)
    log_path = resolved_dir / log_file_name

    logger.remove()
    logger.add(
        str(log_path),
        level=level,
        format=LOG_FORMAT,
        rotation=rotation,
        retention=retention,
        compression=compression,
        encoding="utf-8",
        enqueue=False,
        backtrace=False,
        diagnose=False,
    )
    if enable_console:
        logger.add(
            sys.stderr,
            level=level,
            format=LOG_FORMAT,
            enqueue=False,
        )

    return log_path
