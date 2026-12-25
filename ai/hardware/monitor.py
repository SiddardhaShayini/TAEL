"""Hardware awareness (psutil) and 4-tier graceful degradation engine (TAEL_Vision_Plan.md §20)."""

from __future__ import annotations

from dataclasses import asdict, dataclass
import threading
import time
from typing import Any, Callable, Dict, Literal, Optional

import psutil

DegradationTier = Literal["normal", "constrained", "critical", "emergency"]


@dataclass
class HardwareSnapshot:
    """Point-in-time system and process resource telemetry."""

    total_ram_mb: float
    available_ram_mb: float
    process_rss_mb: float
    cpu_percent: float
    tier: DegradationTier
    warning_message: Optional[str]
    timestamp: float

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class DegradationPolicy:
    """Resource caps and actions derived from the current memory tier."""

    tier: DegradationTier
    max_context_length: int
    max_batch_size: int
    max_threads: int
    max_tokens: int
    pause_rag_indexing: bool
    abort_generation: bool
    unload_embeddings: bool
    warning_message: Optional[str] = None

    def to_hardware_caps(self) -> Dict[str, int]:
        return {
            "max_context_length": self.max_context_length,
            "max_batch_size": self.max_batch_size,
            "max_threads": self.max_threads,
            "max_tokens": self.max_tokens,
        }

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def evaluate_degradation(
    available_ram_mb: float,
    app_config: Optional[Dict[str, Any]] = None,
) -> DegradationPolicy:
    """Map available system RAM (MB) to the 4-tier graceful degradation policy."""
    cfg = app_config or {}
    hw = cfg.get("hardware", {})
    model_cfg = cfg.get("model", {})

    normal_mb = float(hw.get("normal_free_ram_mb", 2560))
    constrained_mb = float(hw.get("constrained_free_ram_mb", 1536))
    critical_mb = float(hw.get("critical_free_ram_mb", 1228))
    emergency_mb = float(hw.get("emergency_free_ram_mb", 700))

    normal_ctx = int(model_cfg.get("context_length", 4096))
    normal_batch = int(model_cfg.get("batch_size", 256))
    max_threads = int(hw.get("max_threads", 4))

    constrained_ctx = int(hw.get("constrained_context_length", 2048))
    constrained_batch = int(hw.get("constrained_batch_size", 128))
    critical_threads = int(hw.get("critical_threads", 2))

    if available_ram_mb < emergency_mb:
        return DegradationPolicy(
            tier="emergency",
            max_context_length=min(1024, constrained_ctx),
            max_batch_size=min(64, constrained_batch),
            max_threads=min(2, critical_threads),
            max_tokens=256,
            pause_rag_indexing=True,
            abort_generation=True,
            unload_embeddings=True,
            warning_message=(
                f"Emergency low RAM ({available_ram_mb:.0f} MB free): "
                "aborting active generation and unloading embeddings to prevent OOM."
            ),
        )

    if available_ram_mb < critical_mb:
        return DegradationPolicy(
            tier="critical",
            max_context_length=constrained_ctx,
            max_batch_size=constrained_batch,
            max_threads=critical_threads,
            max_tokens=512,
            pause_rag_indexing=True,
            abort_generation=False,
            unload_embeddings=False,
            warning_message=(
                f"Critical low RAM ({available_ram_mb:.0f} MB free): "
                f"reducing threads to {critical_threads} and pausing background RAG indexing."
            ),
        )

    if available_ram_mb <= normal_mb:
        capped_tokens = 768 if available_ram_mb < constrained_mb else 1024
        return DegradationPolicy(
            tier="constrained",
            max_context_length=constrained_ctx,
            max_batch_size=constrained_batch,
            max_threads=max_threads,
            max_tokens=capped_tokens,
            pause_rag_indexing=False,
            abort_generation=False,
            unload_embeddings=False,
            warning_message=(
                f"Memory constrained ({available_ram_mb:.0f} MB free): "
                f"reducing context to {constrained_ctx} and batch size to {constrained_batch}."
            ),
        )

    return DegradationPolicy(
        tier="normal",
        max_context_length=normal_ctx,
        max_batch_size=normal_batch,
        max_threads=max_threads,
        max_tokens=1536,
        pause_rag_indexing=False,
        abort_generation=False,
        unload_embeddings=False,
        warning_message=None,
    )


_CURRENT_PROCESS = psutil.Process()


def default_psutil_sampler() -> tuple[float, float, float, float]:
    """Return (total_ram_mb, available_ram_mb, process_rss_mb, cpu_percent)."""
    vm = psutil.virtual_memory()
    rss_mb = _CURRENT_PROCESS.memory_info().rss / (1024 * 1024)
    cpu_pct = psutil.cpu_percent(interval=None)
    return (
        round(vm.total / (1024 * 1024), 2),
        round(vm.available / (1024 * 1024), 2),
        round(rss_mb, 2),
        round(float(cpu_pct), 2),
    )


class HardwareMonitor:
    """Low-overhead background hardware monitor with event-driven sleep (no busy-polling)."""

    def __init__(
        self,
        app_config: Optional[Dict[str, Any]] = None,
        *,
        sampler: Optional[Callable[[], tuple[float, float, float, float]]] = None,
        on_sample: Optional[Callable[[HardwareSnapshot, DegradationPolicy], None]] = None,
        on_emergency: Optional[Callable[[HardwareSnapshot, DegradationPolicy], None]] = None,
    ) -> None:
        self.config = app_config or {}
        self._sampler = sampler or default_psutil_sampler
        self._on_sample = on_sample
        self._on_emergency = on_emergency
        self._interval = max(
            0.5, float(self.config.get("hardware", {}).get("monitor_interval_seconds", 2.0))
        )
        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._last_snapshot: Optional[HardwareSnapshot] = None
        self._last_policy: Optional[DegradationPolicy] = None

        # Prime psutil non-blocking cpu_percent counter once.
        if sampler is None:
            psutil.cpu_percent(interval=None)

    def sample_once(self) -> tuple[HardwareSnapshot, DegradationPolicy]:
        """Collect one resource sample and evaluate the degradation policy."""
        total_mb, avail_mb, rss_mb, cpu_pct = self._sampler()
        policy = evaluate_degradation(avail_mb, self.config)
        snapshot = HardwareSnapshot(
            total_ram_mb=total_mb,
            available_ram_mb=avail_mb,
            process_rss_mb=rss_mb,
            cpu_percent=cpu_pct,
            tier=policy.tier,
            warning_message=policy.warning_message,
            timestamp=time.time(),
        )
        self._last_snapshot = snapshot
        self._last_policy = policy

        if self._on_sample is not None:
            self._on_sample(snapshot, policy)
        if policy.abort_generation and self._on_emergency is not None:
            self._on_emergency(snapshot, policy)

        return snapshot, policy

    def current_policy(self) -> DegradationPolicy:
        """Return latest evaluated policy (sampling once if none exists yet)."""
        if self._last_policy is None:
            _, policy = self.sample_once()
            return policy
        return self._last_policy

    def start(self) -> None:
        """Start the lightweight background sampling thread."""
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run_loop, daemon=True, name="tael-hw-monitor")
        self._thread.start()

    def _run_loop(self) -> None:
        while not self._stop_event.is_set():
            self.sample_once()
            if self._stop_event.wait(timeout=self._interval):
                break

    def stop(self) -> None:
        """Stop the monitoring thread cleanly with zero lingering background work."""
        self._stop_event.set()
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=2.0)
        self._thread = None
